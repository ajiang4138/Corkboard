import sqlite3
from pathlib import Path

VCS_DIR_NAME = ".corkboard"

def init_repo(target_directory: str) -> str:
    """
    Initialize a new Corkboard repository inside the target directory.

    This function creates the repository metadata directory (`.corkboard`)
    along with its required subdirectories and SQLite database. The database
    is initialized with three tables:

    - `commits`: stores commit metadata, including commit ID, message,
    timestamp, and parent commit ID.
    - `blobs`: stores metadata for file objects, including their Blake2b hash,
    uncompressed size, and compression type.
    - `tree`: maps commits to file paths and blob hashes, representing the
    snapshot of files for each commit.

    If a repository already exists in the target directory, the function does
    not overwrite it and instead returns a message indicating that the
    repository is already present.

    Args:
        target_directory (str):
            Path to the directory where the repository should be created.

    Returns:
        str:
            A human-readable status message indicating whether the repository
            was created successfully or already existed.

    Side Effects:
        - Creates the `.corkboard` directory structure on disk.
        - Creates and initializes the `index.db` SQLite database.

    Raises:
        sqlite3.Error:
            May propagate if database creation or table initialization fails.
        OSError:
            May propagate if directory creation fails.
    """
    
    base_path = Path(target_directory)
    vcs_path = base_path / VCS_DIR_NAME
    
    # check if the target directory exists, prevents overwriting
    if vcs_path.exists():
        return f"Repository already exists in {base_path}"

    # create directory
    vcs_path.mkdir(parents=True, exist_ok=True)
    (vcs_path / "commits").mkdir(parents=True, exist_ok=True)
    (vcs_path / "objects").mkdir(parents=True, exist_ok=True)
    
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
    
    cursor.execute('''
    CREATE TABLE staging (
        file_path TEXT PRIMARY KEY,
        blob_hash TEXT,
        status TEXT NOT NULL,
        FOREIGN KEY (blob_hash) REFERENCES blobs(hash)
    )
    ''')
    
    conn.commit()
    conn.close()
    
    return f"Initialized empty VCS repository in {vcs_path}"

def get_repo_paths(repo_path: str) -> dict[str, Path]:
    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    return {
        "repo_base": repo_base,
        "vcs_path": vcs_path,
        "db_path": vcs_path / "index.db",
        "objects_dir": vcs_path / "objects",
        "commits_dir": vcs_path / "commits",
    }