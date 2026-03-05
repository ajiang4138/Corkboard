import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

from vcs_core import VCS_DIR_NAME, read_and_hash_file, store_blob


def get_latest_commit(cursor: sqlite3.Cursor) -> str | None:
    """
    Retrieves the hash of the latest commit from the VCS repository.

    Args:
        repo_path (str): The path to the VCS repository.
    Returns:
        str: The hash of the latest commit, or None if no commits exist.'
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
    
    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"
    
    if not vcs_path.exists():
        raise FileNotFoundError(f"VCS repository not found at {vcs_path}")
    
    files_to_commit = []
    
    for filepath in repo_base.rglob("*"):
        if filepath.is_dir():
            continue
            
        if VCS_DIR_NAME in filepath.parts or "__pycache__" in filepath.parts or filepath.name.startswith("."):
            continue
        
        files_to_commit.append(filepath)
    
    if not files_to_commit:
        raise ValueError("No files to commit.")
    
    # Maybe here?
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
    
    for filepath in files_to_commit:
        # get relative path, so commit is portable
        relative_path = str(filepath.relative_to(repo_base))
        
        file_hash, file_data = read_and_hash_file(str(filepath))
        store_blob(str(repo_path), file_hash, file_data)
        
        cursor.execute('''
            INSERT INTO tree (id, file_path, blob_hash)
            VALUES (?, ?, ?)
        ''', (commit_id, relative_path, file_hash))
    
    conn.commit()
    conn.close()
    
    return commit_id