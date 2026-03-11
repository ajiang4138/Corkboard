import sqlite3
from pathlib import Path

from push_core import get_latest_commit
from vcs_core import VCS_DIR_NAME
from vcs_inspect import get_blob_data


def _get_repo_paths(repo_path: str) -> tuple[Path, Path, Path]:
    """
    Resolve and validate core repository paths.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        tuple[Path, Path, Path]: (repo_base, vcs_path, db_path)

    Raises:
        FileNotFoundError: If the Corkboard metadata directory does not exist.
    """

    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"

    if not vcs_path.exists() or not db_path.exists():
        raise FileNotFoundError(f"VCS repository not found at {vcs_path}")

    return repo_base, vcs_path, db_path


def _get_tree_map_for_commit(cursor: sqlite3.Cursor, commit_id: str) -> dict[str, str]:
    """
    Load the tree mapping for a specific commit id.

    Args:
        cursor (sqlite3.Cursor): Active DB cursor.
        commit_id (str): Commit id to resolve.

    Returns:
        dict[str, str]: Mapping of relative file path -> blob hash.

    Raises:
        ValueError: If the commit does not exist.
    """

    cursor.execute('SELECT id FROM commits WHERE id = ?', (commit_id,))
    commit_exists = cursor.fetchone() is not None
    if not commit_exists:
        raise ValueError(f"Commit {commit_id} not found")

    cursor.execute(
        '''
        SELECT file_path, blob_hash
        FROM tree
        WHERE commit_id = ?
        ORDER BY file_path ASC
        ''',
        (commit_id,),
    )

    return {row[0]: row[1] for row in cursor.fetchall()}


def pull_commit(repo_path: str, commit_id: str | None = None, clean: bool = True) -> str:
    """
    Restore the repository working tree from a commit snapshot.

    If `commit_id` is omitted, the latest commit is pulled. The function writes
    all files from the target commit tree into the working tree. When `clean` is
    True, files that are tracked in the current latest commit but absent in the
    target commit are deleted from disk.

    Args:
        repo_path (str): Path to the repository working tree.
        commit_id (str | None): Target commit id to pull. Uses latest if None.
        clean (bool): Whether to delete now-obsolete tracked files.

    Returns:
        str: The commit id that was pulled.

    Raises:
        ValueError: If there are no commits, or a specific commit does not exist.
    """

    repo_base, _, db_path = _get_repo_paths(repo_path)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    latest_commit_id = get_latest_commit(cursor)
    if not latest_commit_id:
        conn.close()
        raise ValueError('No commits available to pull')

    target_commit_id = commit_id or latest_commit_id
    target_tree_map = _get_tree_map_for_commit(cursor, target_commit_id)

    current_tree_map = {}
    if clean and latest_commit_id:
        current_tree_map = _get_tree_map_for_commit(cursor, latest_commit_id)

    conn.close()

    for relative_path, blob_hash in target_tree_map.items():
        file_bytes = get_blob_data(str(repo_base), blob_hash)
        destination = repo_base / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(file_bytes)

    if clean:
        paths_to_remove = set(current_tree_map.keys()) - set(target_tree_map.keys())
        for relative_path in paths_to_remove:
            file_path = repo_base / relative_path
            if file_path.exists() and file_path.is_file():
                file_path.unlink()
                _remove_empty_parent_directories(file_path.parent, repo_base)

    return target_commit_id


def _remove_empty_parent_directories(path: Path, stop_at: Path) -> None:
    """
    Remove empty parent directories up to (but excluding) the repository root.

    Args:
        path (Path): Starting directory to attempt removing.
        stop_at (Path): Repository root path where cleanup stops.
    """

    current = path
    while current != stop_at:
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent
