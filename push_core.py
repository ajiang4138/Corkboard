import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

from vcs_core import VCS_DIR_NAME, read_and_hash_file, store_blob


def get_latest_commit(cursor: sqlite3.Cursor) -> str | None:
    """
    Retrieves the hash of the latest commit using a database cursor.

    Args:
        cursor (sqlite3.Cursor): An open SQLite cursor for the repository database.

    Returns:
        str | None: The hash of the latest commit, or None if no commits exist.
    """
    
    cursor.execute('''
        SELECT id FROM commits ORDER BY timestamp DESC LIMIT 1
    ''')
    
    row = cursor.fetchone()
    
    return row[0] if row else None

def create_commit(repo_path: str, message: str) -> str:
    """
    Creates a new commit in the VCS repository with the given message.

    Args:
        repo_path (str): The path to the VCS repository.
        message (str): The commit message describing the changes.
        
    Returns:
        str: The hash of the newly created commit.
    """
    
    repo_base, vcs_path, db_path = _get_repo_paths(repo_path)
    
    files_to_commit = []
    
    for filepath in repo_base.rglob("*"):
        if filepath.is_dir():
            continue
            
        if VCS_DIR_NAME in filepath.parts or "__pycache__" in filepath.parts or filepath.name.startswith("."):
            continue
        
        files_to_commit.append(filepath)
    
    if not files_to_commit:
        raise ValueError("No files to commit.")
    
    # Store blobs to prevent concurrency locking
    # Relative paths to ensure portable commits
    blob_mappings = []
    for filepath in files_to_commit:
        relative_path = str(filepath.relative_to(repo_base))
        
        file_hash, file_data = read_and_hash_file(str(filepath))
        store_blob(str(repo_base), file_hash, file_data)
        
        blob_mappings.append((relative_path, file_hash))
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    parent_id = get_latest_commit(cursor)
    timestamp = datetime.now().isoformat()
    
    commit_data = f"{message}\n{timestamp}\n{parent_id or ''}".encode()
    commit_id = hashlib.sha1(commit_data).hexdigest()
    
    cursor.execute('''
        INSERT INTO commits (id, message, timestamp, parent_id)
        VALUES (?, ?, ?, ?)
    ''', (commit_id, message, timestamp, parent_id))
    
    for relative_path, file_hash in blob_mappings:
        
        cursor.execute('''
            INSERT INTO tree (commit_id, file_path, blob_hash)
            VALUES (?, ?, ?)
        ''', (commit_id, relative_path, file_hash))
    
    conn.commit()
    conn.close()
    
    return commit_id

def commit_staged(repo_path: str, message: str) -> str:
    """
    Create a new commit from the current contents of the `staging` table.

    The function reads staged entries, builds the new tree from the parent
    commit, inserts the commit and tree rows, clears staging, and returns the
    new commit id.

    Args:
        repo_path (str): Path to the repository working tree.
        message (str): Commit message.

    Returns:
        str: The Blake2b hex commit id for the newly created commit.

    Raises:
        ValueError: If there are no staged changes to commit.
    """

    repo_base, vcs_path, db_path = _get_repo_paths(repo_path)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    staged = _read_staged_entries(cursor)
    if not staged:
        conn.close()
        raise ValueError('No staged changes to commit')

    parent_id = get_latest_commit(cursor)

    new_tree = _apply_staged_changes_to_tree(cursor, parent_id, staged)

    timestamp = datetime.now().isoformat()
    commit_data = f"{message}\n{timestamp}\n{parent_id or ''}".encode()
    commit_id = hashlib.sha1(commit_data).hexdigest()

    _save_commit_and_tree(cursor, commit_id, message, timestamp, parent_id, new_tree)

    _clear_staging_entries(cursor)

    conn.commit()
    conn.close()

    return commit_id


def _get_repo_paths(repo_path: str):
    """
    Ensure repository helper paths exist and return commonly used Path objects.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        tuple[Path, Path, Path]: A tuple of (repo_base, vcs_path, db_path).

    Raises:
        FileNotFoundError: If the VCS metadata directory does not exist.
    """

    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"

    if not vcs_path.exists():
        raise FileNotFoundError(f"VCS repository not found at {vcs_path}")

    return repo_base, vcs_path, db_path


def _list_trackable_files(repo_base: Path) -> list[Path]:
    """
    Recursively collect non-ignored files from the repository working tree.

    Args:
        repo_base (Path): The repository base path to scan.

    Returns:
        list[Path]: List of file paths to consider for staging/commit.
    """

    files = []
    for filepath in repo_base.rglob("*"):
        if filepath.is_dir():
            continue
        if VCS_DIR_NAME in filepath.parts or "__pycache__" in filepath.parts or filepath.name.startswith("."):
            continue
        files.append(filepath)
    return files


def _load_latest_tree_map(db_path: Path) -> dict:
    """
    Load the mapping of file paths to blob hashes for the latest commit.

    Args:
        db_path (Path): Path to the repository index database file.

    Returns:
        dict: Mapping of `file_path` -> `blob_hash` for the latest commit. Returns
        an empty dict when there are no commits.
    """

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    parent_id = get_latest_commit(cursor)

    last_tree_map: dict = {}
    if parent_id:
        cursor.execute('SELECT file_path, blob_hash FROM tree WHERE commit_id = ?', (parent_id,))
        for row in cursor.fetchall():
            last_tree_map[row[0]] = row[1]

    conn.close()
    return last_tree_map


def _classify_worktree_changes(files_in_worktree: list[Path], last_tree_map: dict, repo_base: Path):
    """
    Compare the working tree against the previous commit and store any new blobs.

    Args:
        files_in_worktree (list[Path]): Files discovered in the working tree.
        last_tree_map (dict): Mapping of previously committed file_path -> blob_hash.
        repo_base (Path): Base path of the repository (used for storing blobs).

    Returns:
        tuple: Four lists `(added, modified, deleted, unchanged)` where each
        entry is a tuple `(relative_path, blob_hash)`. `deleted` contains the
        previous blob hashes for removed files.
    """

    added = []
    modified = []
    unchanged = []
    current_paths = set()

    for filepath in files_in_worktree:
        relative_path = str(filepath.relative_to(repo_base))
        current_paths.add(relative_path)

        file_hash, file_data = read_and_hash_file(str(filepath))

        prev_hash = last_tree_map.get(relative_path)
        if prev_hash is None:
            added.append((relative_path, file_hash))
            store_blob(str(repo_base), file_hash, file_data)
        elif prev_hash != file_hash:
            modified.append((relative_path, file_hash))
            store_blob(str(repo_base), file_hash, file_data)
        else:
            unchanged.append((relative_path, file_hash))

    deleted = []
    for prev_path, prev_hash in last_tree_map.items():
        if prev_path not in current_paths:
            deleted.append((prev_path, prev_hash))

    return added, modified, deleted, unchanged


def _save_staging_entries(db_path: Path, added, modified, deleted):
    """
    Persist staging entries into the `staging` table, creating the table if needed.

    Args:
        db_path (Path): Path to the repository index database.
        added (list): List of `(file_path, blob_hash)` tuples to mark as 'add'.
        modified (list): List of `(file_path, blob_hash)` tuples to mark as 'modify'.
        deleted (list): List of `(file_path, blob_hash)` tuples to mark as 'delete'.

    Returns:
        None
    """

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS staging (
            file_path TEXT PRIMARY KEY,
            blob_hash TEXT,
            action TEXT NOT NULL
        )
    ''')

    cursor.execute('DELETE FROM staging')

    for path, h in added:
        cursor.execute('INSERT INTO staging (file_path, blob_hash, action) VALUES (?, ?, ?)', (path, h, 'add'))
    for path, h in modified:
        cursor.execute('INSERT INTO staging (file_path, blob_hash, action) VALUES (?, ?, ?)', (path, h, 'modify'))
    for path, h in deleted:
        cursor.execute('INSERT INTO staging (file_path, blob_hash, action) VALUES (?, ?, ?)', (path, h, 'delete'))

    conn.commit()
    conn.close()


def stage_changes(repo_path: str) -> dict:
    """
    Scan the working tree, detect changes vs the latest commit, store any
    new/modified blobs and write staging entries into the DB.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        dict: Mapping with keys `'added'`, `'modified'`, `'deleted'`,
        and `'unchanged'`. Each value is a list of `(relative_path, blob_hash)`.
    """

    repo_base, vcs_path, db_path = _get_repo_paths(repo_path)

    files_in_worktree = _list_trackable_files(repo_base)
    last_tree_map = _load_latest_tree_map(db_path)

    added, modified, deleted, unchanged = _classify_worktree_changes(files_in_worktree, last_tree_map, repo_base)

    _save_staging_entries(db_path, added, modified, deleted)

    return {
        'added': added,
        'modified': modified,
        'deleted': deleted,
        'unchanged': unchanged,
    }


def _read_staged_entries(cursor: sqlite3.Cursor):
    """
    Fetch staged entries from an open database cursor.

    Args:
        cursor (sqlite3.Cursor): Active SQLite cursor for the repo DB.

    Returns:
        list[tuple]: List of `(file_path, blob_hash, action)` tuples.
    """

    cursor.execute('SELECT file_path, blob_hash, action FROM staging')
    return cursor.fetchall()


def _apply_staged_changes_to_tree(cursor: sqlite3.Cursor, parent_id: str, staged):
    """
    Construct a new tree mapping by applying staged operations to the parent tree.

    Args:
        cursor (sqlite3.Cursor): Active DB cursor.
        parent_id (str): Parent commit id (or None).
        staged (iterable): Iterable of staged tuples `(file_path, blob_hash, action)`.

    Returns:
        dict: New mapping of file_path -> blob_hash for the resulting tree.
    """

    last_tree_map: dict = {}
    if parent_id:
        cursor.execute('SELECT file_path, blob_hash FROM tree WHERE commit_id = ?', (parent_id,))
        for row in cursor.fetchall():
            last_tree_map[row[0]] = row[1]

    new_tree = dict(last_tree_map)
    for path, blob_hash, action in staged:
        if action in ('add', 'modify'):
            if not blob_hash:
                raise ValueError(f"Staged entry for {path} missing blob hash")
            new_tree[path] = blob_hash
        elif action == 'delete':
            new_tree.pop(path, None)

    return new_tree


def _save_commit_and_tree(cursor: sqlite3.Cursor, commit_id: str, message: str, timestamp: str, parent_id: str, new_tree: dict):
    """
    Insert a commit record and its tree entries into the database using the
    supplied cursor.

    Args:
        cursor (sqlite3.Cursor): Active DB cursor inside a transaction.
        commit_id (str): New commit id.
        message (str): Commit message.
        timestamp (str): Commit timestamp.
        parent_id (str): Parent commit id or None.
        new_tree (dict): Mapping of file_path -> blob_hash for the commit.

    Returns:
        None
    """

    cursor.execute('INSERT INTO commits (id, message, timestamp, parent_id) VALUES (?, ?, ?, ?)', (commit_id, message, timestamp, parent_id))
    for file_path, blob_hash in new_tree.items():
        cursor.execute('INSERT INTO tree (commit_id, file_path, blob_hash) VALUES (?, ?, ?)', (commit_id, file_path, blob_hash))


def _clear_staging_entries(cursor: sqlite3.Cursor):
    """
    Clear all entries from the `staging` table using the provided cursor.

    Args:
        cursor (sqlite3.Cursor): Active DB cursor.

    Returns:
        None
    """

    cursor.execute('DELETE FROM staging')
