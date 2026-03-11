import sqlite3
from pathlib import Path

from vcs_core import VCS_DIR_NAME


def view_added_files(repo_path: str) -> list[str]:
    """
    View all currently staged added files.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        list[str]: Sorted list of staged added file paths.
    """

    return _fetch_staged_files_by_action(repo_path, "add")


def view_modified_files(repo_path: str) -> list[str]:
    """
    View all currently staged modified files.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        list[str]: Sorted list of staged modified file paths.
    """

    return _fetch_staged_files_by_action(repo_path, "modify")


def view_deleted_files(repo_path: str) -> list[str]:
    """
    View all currently staged deleted files.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        list[str]: Sorted list of staged deleted file paths.
    """

    return _fetch_staged_files_by_action(repo_path, "delete")

def _get_repo_db_path(repo_path: str) -> Path:
    """
    Resolve and validate the repository database path.

    Args:
        repo_path (str): Path to the repository working tree.

    Returns:
        Path: Path to the repository index database.

    Raises:
        FileNotFoundError: If the VCS metadata directory does not exist.
    """

    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME

    if not vcs_path.exists():
        raise FileNotFoundError(f"VCS repository not found at {vcs_path}")

    return vcs_path / "index.db"


def _fetch_staged_files_by_action(repo_path: str, action: str) -> list[str]:
    """
    Fetch staged file paths filtered by action.

    Args:
        repo_path (str): Path to the repository working tree.
        action (str): One of 'add', 'modify', or 'delete'.

    Returns:
        list[str]: Sorted list of relative file paths with the requested staged action.
    """

    if action not in {"add", "modify", "delete"}:
        raise ValueError("action must be one of: add, modify, delete")

    db_path = _get_repo_db_path(repo_path)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='staging'"
    )
    has_staging_table = cursor.fetchone() is not None
    if not has_staging_table:
        conn.close()
        return []

    cursor.execute(
        """
        SELECT file_path
        FROM staging
        WHERE action = ?
        ORDER BY file_path ASC
        """,
        (action,),
    )

    files = [row[0] for row in cursor.fetchall()]

    conn.close()
    return files
    return files
