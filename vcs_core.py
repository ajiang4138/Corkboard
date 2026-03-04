import sqlite3
from pathlib import Path

VCS_DIR_NAME = ".myvcs"

# TODO: let users choose directory to store vcs data, default to .myvcs in current directory
def init_repo(target_directory: str) -> str:
    """
    Initializes a new VCS repository in the specified target directory.

    Args:
        target_directory (str): The path to the directory where the repository should be initialized.

    Returns:
        str: A message indicating the result of the initialization process.
    """
    
    base_path = Path(target_directory)
    vcs_path = base_path / VCS_DIR_NAME
    
    # check if the target directory exists, prevents overwriting
    if vcs_path.exists():
        return f"Repository already exists in {base_path}"
    
    # no parents, exist check above
    vcs_path.mkdir()
    (vcs_path / "commits").mkdir()
    
    # database setup
    db_path = vcs_path / "index.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # commits table
    cursor.execute('''
        CREATE TABLE commits (
            id TEXT PRIMARY KEY,
            message TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            parent_id TEXT
            )
    ''')
    
    # blobs table
    cursor.execute('''
        CREATE TABLE blobs (
            hash TEXT PRIMARY KEY,
            size_bytes INTEGER NOT NULL,
            compression_type TEXT NOT NULL
        )
    ''')
    
    # tree table
    cursor.execute('''
        CREATE TABLE tree (
            commit_id TEXT NOT NULL,
            file_path TEXT NOT NULL,
            blob_hash TEXT NOT NULL,
            FOREIGN KEY (commit_id) REFERENCES commits(id),
            FOREIGN KEY (blob_hash) REFERENCES blobs(hash)
        )
    ''')
    
    conn.commit()
    conn.close()
    
    return f"Initialized empty VCS repository in {vcs_path}"



if __name__ == "__main__":
    print(init_repo("."))