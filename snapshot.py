import hashlib
import sqlite3
from difflib import unified_diff
from datetime import datetime, timezone
from pathlib import Path

from core import VCS_DIR_NAME, ensure_commit_schema
from utils import get_blob_data, read_and_hash_file, store_blob


def get_head_commit_id(repo_path: str) -> str | None:
    """
    Return the most recent commit ID, or None if no commits exist yet.
    """
    
    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"
    
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id FROM commits
            ORDER BY timestamp DESC, rowid DESC
            LIMIT 1
        ''')
        
        row = cursor.fetchone()
    
    return row[0] if row else None

def get_head_snapshot(repo_path: str) -> dict[str, str]:
    """
    Return the latest committed snapshot as:
        {file_path: blob_hash}
    """
    
    head_commit_id = get_head_commit_id(repo_path)
    
    if head_commit_id is None:
        return {}
    
    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"
    
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT file_path, blob_hash FROM tree
            WHERE commit_id = ?
        ''', (head_commit_id,))
        
        rows = cursor.fetchall()
    
    return {file_path: blob_hash for file_path, blob_hash in rows}

def get_staging_entries(repo_path: str) -> dict[str, tuple[str | None, str]]:
    """
    Return staging rows as:
        [(file_path, blob_hash, status), ...]
    """
    
    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"
    
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT file_path, blob_hash, status FROM staging
        ''')
        
        rows = cursor.fetchall()
    
    return {file_path: (blob_hash, status) for file_path, blob_hash, status in rows}


def build_index_snapshot(
    head_snapshot: dict[str, str],
    staging_entries: dict[str, tuple[str | None, str]]
) -> dict[str, str]:
    """
    Return the effective staged snapshot by applying staging entries to HEAD.

    Starts from the latest committed snapshot and overlays staged additions,
    modifications, and deletions. 
    
    Deletions remove paths from the result, and all other staged entries replace or insert the path's blob hash.
    """
    index_snapshot = dict(head_snapshot)

    for file_path, (blob_hash, status) in staging_entries.items():
        if status == "deleted":
            index_snapshot.pop(file_path, None)
        else:
            if blob_hash is None:
                raise ValueError(
                    f"Staged entry for {file_path} has status '{status}' but no blob hash"
                )
            index_snapshot[file_path] = blob_hash

    return index_snapshot

def get_working_snapshot(repo_path: str) -> dict[str, str]:
    """
    Walk the working directory and return:
        {relative_file_path: current_blob_hash}

    Skips anything inside .corkboard.
    """
    
    repo_base = Path(repo_path).resolve()
    snapshot = dict[str, str]()
    
    for path in repo_base.rglob('*'):
        if not path.is_file():
            continue
    
        if VCS_DIR_NAME in path.parts:
            continue
        
        relative_path = path.relative_to(repo_base).as_posix()
        file_hash, _ = read_and_hash_file(str(path))
        
        snapshot[relative_path] = file_hash
    
    return snapshot

def get_status(repo_path: str) -> dict[str, str]:
    """
    Compute repository status by comparing:

    - HEAD vs INDEX   -> staged changes
    - INDEX vs WORKTREE -> unstaged changes
    - WORKTREE vs INDEX -> untracked files

    Returns:
        {
            "staged": [(kind, path), ...],
            "unstaged": [(kind, path), ...],
            "untracked": [path, ...]
        }
    """
    
    head_snapshot = get_head_snapshot(repo_path)
    staging_entries = get_staging_entries(repo_path)
    index_snapshot = build_index_snapshot(head_snapshot, staging_entries)
    working_snapshot = get_working_snapshot(repo_path)
    
    staged: list[tuple[str, str]] = []
    unstaged: list[tuple[str, str]] = []
    untracked: list[str] = []
    
    # Check staged changes (HEAD vs INDEX)
    all_head_index_paths = set(head_snapshot) | set(index_snapshot)
    
    for path in sorted(all_head_index_paths):
        in_head = path in head_snapshot
        in_index = path in index_snapshot
        
        if not in_head and in_index:
            staged.append(('new file', path))
        elif in_head and not in_index:
            staged.append(('deleted', path))
        elif in_head and in_index and head_snapshot[path] != index_snapshot[path]:
            staged.append(('modified', path))
            
    # check unstaged changes (INDEX vs WORKTREE)
    all_index_working_paths = set(index_snapshot) | set(working_snapshot)
    
    for path in sorted(all_index_working_paths):
        in_index = path in index_snapshot
        in_working = path in working_snapshot
        
        if not in_index and in_working:
            untracked.append(path)
        elif in_index and not in_working:
            unstaged.append(('deleted', path))
        elif in_index and in_working and index_snapshot[path] != working_snapshot[path]:
            unstaged.append(('modified', path))
            
    return {
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked
    }


def _read_working_file_bytes(repo_path: str, file_path: str) -> bytes | None:
    repo_base = Path(repo_path).resolve()
    target_path = repo_base / file_path

    if not target_path.exists() or not target_path.is_file():
        return None

    return target_path.read_bytes()


def _render_diff_text(
    before_bytes: bytes | None,
    after_bytes: bytes | None,
    *,
    before_label: str,
    after_label: str,
    file_path: str,
) -> str:
    if before_bytes == after_bytes:
        return "No content changes detected."

    before_bytes = before_bytes or b""
    after_bytes = after_bytes or b""

    try:
        before_text = before_bytes.decode("utf-8")
        after_text = after_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return (
            f"Binary diff unavailable for {file_path}.\n"
            f"{before_label} bytes: {len(before_bytes)}\n"
            f"{after_label} bytes: {len(after_bytes)}\n"
        )

    diff_lines = list(
        unified_diff(
            before_text.splitlines(keepends=True),
            after_text.splitlines(keepends=True),
            fromfile=before_label,
            tofile=after_label,
            lineterm="",
        )
    )

    if not diff_lines:
        return "No content changes detected."

    return "\n".join(diff_lines)


def get_change_diff(repo_path: str, file_path: str, row_kind: str) -> str:
    """
    Return a unified diff for a file in the current working set.

    row_kind controls which snapshots are compared:
    - staged: HEAD vs index
    - unstaged: index vs working tree
    - untracked: empty vs working tree
    """

    normalized_kind = row_kind.lower()

    if normalized_kind == "staged":
        head_snapshot = get_head_snapshot(repo_path)
        staging_entries = get_staging_entries(repo_path)
        index_snapshot = build_index_snapshot(head_snapshot, staging_entries)

        before_hash = head_snapshot.get(file_path)
        after_hash = index_snapshot.get(file_path)

        before_bytes = get_blob_data(repo_path, before_hash) if before_hash else None
        after_bytes = get_blob_data(repo_path, after_hash) if after_hash else None

        return _render_diff_text(
            before_bytes,
            after_bytes,
            before_label="HEAD",
            after_label="INDEX",
            file_path=file_path,
        )

    if normalized_kind == "unstaged":
        head_snapshot = get_head_snapshot(repo_path)
        staging_entries = get_staging_entries(repo_path)
        index_snapshot = build_index_snapshot(head_snapshot, staging_entries)
        working_bytes = _read_working_file_bytes(repo_path, file_path)

        before_hash = index_snapshot.get(file_path)
        before_bytes = get_blob_data(repo_path, before_hash) if before_hash else None

        return _render_diff_text(
            before_bytes,
            working_bytes,
            before_label="INDEX",
            after_label="WORKTREE",
            file_path=file_path, 
        )

    if normalized_kind == "untracked":
        working_bytes = _read_working_file_bytes(repo_path, file_path)

        return _render_diff_text(
            None,
            working_bytes,
            before_label="EMPTY",
            after_label="WORKTREE",
            file_path=file_path,
        )

    raise ValueError(f"Unsupported change row kind: {row_kind}")
    
def get_commit_snapshot(repo_path: str, commit_id: str) -> dict[str, str]:
    """
    Return the full snapshot for a specific commit as:
        {file_path: blob_hash}
    """
    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT file_path, blob_hash
            FROM tree
            WHERE commit_id = ?
            """,
            (commit_id,)
        )
        rows = cursor.fetchall()

    return {file_path: blob_hash for file_path, blob_hash in rows}

def commit_exists(repo_path: str, commit_id: str) -> bool:
    """
    Return True if the commit exists in the commits table.
    """
    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM commits WHERE id = ?",
            (commit_id,)
        )
        return cursor.fetchone() is not None
    
def add_file(repo_path: str, file_path: str) -> str:
    """
    Stage a file for the next commit.

    This reads the file from the working directory, hashes its current content,
    stores the corresponding blob in the object store, and records the staged
    version in the staging table.

    Args:
        repo_path: Path to the repository root.
        file_path: Path to the file relative to the repository root.

    Returns:
        A human-readable message describing the staged file.
    """
    repo_base = Path(repo_path).resolve()
    abs_file_path = (repo_base / file_path).resolve()

    if not abs_file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    if not abs_file_path.is_file():
        raise ValueError(f"Not a regular file: {file_path}")

    if VCS_DIR_NAME in abs_file_path.parts:
        raise ValueError("Cannot stage files inside .corkboard")

    try:
        rel_path = abs_file_path.relative_to(repo_base).as_posix()
    except ValueError:
        raise ValueError(f"File '{file_path}' is outside the repository")

    file_hash, content = read_and_hash_file(str(abs_file_path))
    store_blob(repo_path, file_hash, content)

    db_path = repo_base / VCS_DIR_NAME / "index.db"

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO staging (file_path, blob_hash, status)
            VALUES (?, ?, ?)
            ON CONFLICT(file_path) DO UPDATE SET
                blob_hash = excluded.blob_hash,
                status = excluded.status
        """, (rel_path, file_hash, "tracked"))
        conn.commit()

    return f"Staged {rel_path}"

def add_files(repo_path: str, file_paths: list[str]) -> list[str]:
    """
    Stage multiple files for the next commit.

    Args:
        repo_path: Path to the repository root.
        file_paths: List of file paths relative to the repository root.

    Returns:
        A list of human-readable messages describing the staged files.
    """
    return [add_file(repo_path, path) for path in file_paths]

def reset_file(repo_path: str, file_path: str) -> str:
    """
    Unstage a file while keeping its working directory contents unchanged.

    This removes the file's entry from the staging table. The effective index
    then falls back to whatever exists in HEAD for that path.

    Args:
        repo_path: Path to the repository root.
        file_path: Path to the file relative to the repository root.

    Returns:
        A human-readable status message.
    """
    repo_base = Path(repo_path).resolve()
    abs_path = (repo_base / file_path).resolve()

    try:
        rel_path = abs_path.relative_to(repo_base).as_posix()
    except ValueError:
        raise ValueError(f"File '{file_path}' is outside the repository")

    db_path = repo_base / VCS_DIR_NAME / "index.db"

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT 1 FROM staging WHERE file_path = ?",
            (rel_path,)
        )
        exists = cursor.fetchone()

        if not exists:
            return f"No staged changes to reset for {rel_path}"

        cursor.execute(
            "DELETE FROM staging WHERE file_path = ?",
            (rel_path,)
        )
        conn.commit()

    return f"Unstaged {rel_path}"

def reset_files(repo_path: str, file_paths: list[str]) -> list[str]:
    """
    Unstage multiple files while keeping their working directory contents unchanged.

    Args:
        repo_path: Path to the repository root.
        file_paths: List of file paths relative to the repository root.

    Returns:
        A list of human-readable status messages.
    """
    return [reset_file(repo_path, path) for path in file_paths]

def remove_file(repo_path: str, file_path: str) -> str:
    """
    Stage a tracked file deletion for the next commit.
    """
    repo_base = Path(repo_path).resolve()
    abs_path = (repo_base / file_path).resolve()

    try:
        rel_path = abs_path.relative_to(repo_base).as_posix()
    except ValueError:
        raise ValueError(f"File '{file_path}' is outside the repository")

    db_path = repo_base / VCS_DIR_NAME / "index.db"
    head_snapshot = get_head_snapshot(repo_path)

    if rel_path not in head_snapshot:
        raise ValueError(f"Cannot stage deletion for untracked file: {rel_path}")

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO staging (file_path, blob_hash, status)
            VALUES (?, ?, ?)
            ON CONFLICT(file_path) DO UPDATE SET
                blob_hash = excluded.blob_hash,
                status = excluded.status
            """,
            (rel_path, None, "deleted"),
        )
        conn.commit()

    return f"Staged deletion of {rel_path}"

def commit_staged(repo_path: str, title: str, message: str = "") -> str:
    """
    Commit the current staged snapshot as a new commit.

    This creates a new commit row, writes the effective index snapshot into
    the tree table, and clears the staging area.

    Args:
        repo_path: Path to the repository root.
        title: Required commit title.
        message: Optional extended commit message.

    Returns:
        The new commit ID.

    Raises:
        ValueError: If the commit title is empty or there are no staged changes.
    """
    if not title or not title.strip():
        raise ValueError("Commit title cannot be empty")

    ensure_commit_schema(repo_path)

    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"

    head_commit_id = get_head_commit_id(repo_path)
    head_snapshot = get_head_snapshot(repo_path)
    staging_entries = get_staging_entries(repo_path)

    if not staging_entries:
        raise ValueError("No staged changes to commit")

    index_snapshot = build_index_snapshot(head_snapshot, staging_entries)

    if index_snapshot == head_snapshot:
        raise ValueError("No changes to commit.")

    clean_title = title.strip()
    clean_message = message.strip()
    timestamp = datetime.now(timezone.utc).isoformat()

    commit_material = "\n".join(
        [
            f"title: {clean_title}",
            f"message: {clean_message}",
            f"parent: {head_commit_id or ''}",
            f"timestamp: {datetime.now(timezone.utc).isoformat()}",
            *[
                f"{file_path}:{blob_hash}"
                for file_path, blob_hash in sorted(index_snapshot.items())
            ],
        ]
    )

    commit_id = hashlib.blake2b(commit_material.encode('utf-8')).hexdigest()

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()

        try:
            cursor.execute("BEGIN")

            cursor.execute(
                """
                INSERT INTO commits (id, title, message, timestamp, parent_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (commit_id, clean_title, clean_message or None, timestamp, head_commit_id),
            )

            tree_rows = [
                (commit_id, file_path, blob_hash)
                for file_path, blob_hash in sorted(index_snapshot.items())
            ]

            if tree_rows:
                cursor.executemany(
                    """
                    INSERT INTO tree (commit_id, file_path, blob_hash)
                    VALUES (?, ?, ?)
                    """,
                    tree_rows,
                )

            cursor.execute("DELETE FROM staging")
            conn.commit()

        except Exception:
            conn.rollback()
            raise

    return commit_id

def restore_working_tree(
    repo_path: str,
    target_snapshot: dict[str, str],
    current_snapshot: dict[str, str]
) -> None:
    """
    Rewrite tracked files in the working directory to match target_snapshot.

    - Files present in current_snapshot but absent in target_snapshot are deleted.
    - Files in target_snapshot are restored from blob storage.
    - Untracked files are left alone.
    """
    repo_base = Path(repo_path).resolve()

    # Delete tracked files that should no longer exist
    files_to_delete = set(current_snapshot) - set(target_snapshot)

    for rel_path in files_to_delete:
        target_path = repo_base / rel_path

        if target_path.exists() and target_path.is_file():
            target_path.unlink()

            # Clean up empty directories
            parent = target_path.parent
            while parent != repo_base:
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent

    # Restore tracked files from blobs
    for rel_path, blob_hash in target_snapshot.items():
        target_path = repo_base / rel_path
        target_path.parent.mkdir(parents=True, exist_ok=True)

        content = get_blob_data(repo_path, blob_hash)
        with open(target_path, "wb") as f:
            f.write(content)

def restore_commit(repo_path: str, commit_id: str) -> str:
    """
    Restore the working directory to match a specific commit snapshot.

    This does not delete commit history. It rewrites tracked files in the
    working directory to match the target commit and clears the staging area.
    Untracked files are preserved.

    Args:
        repo_path: Path to the repository root.
        commit_id: The commit ID to restore.

    Returns:
        A human-readable message describing the restore operation.
    """
    if not commit_exists(repo_path, commit_id):
        raise ValueError(f"Commit {commit_id} does not exist.")

    repo_base = Path(repo_path).resolve()
    db_path = repo_base / VCS_DIR_NAME / "index.db"

    current_snapshot = get_head_snapshot(repo_path)
    target_snapshot = get_commit_snapshot(repo_path, commit_id)

    # Restore files on disk. 
    # If this fails, DB state is unchanged.
    restore_working_tree(
        repo_path,
        target_snapshot=target_snapshot,
        current_snapshot=current_snapshot
    )

    # Clear staging so index state doesn't conflict with restored files
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM staging")
        conn.commit()

    return f"Restored working tree to commit {commit_id}"