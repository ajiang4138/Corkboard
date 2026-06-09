import sqlite3
from pathlib import Path

VCS_DIR_NAME = ".corkboard"


def init_repo(target_directory: str) -> str:
    """
    Initialize a new Corkboard repository inside the target directory.

    This function creates the repository directory (`.corkboard`) along with
    its required subdirectories and database. The database is initialized with four tables:

    - `commits`: stores commit metadata, including commit ID, title, optional message, timestamp, and parent commit ID.
    - `blobs`: stores metadata for file objects, including their Blake2b hash, uncompressed size, and compression type.
    - `tree`: maps commits to file paths and blob hashes
    - `staging`: stores staged file state before commit creation.

    If a repository already exists in the target directory, the function does not overwrite it. 
    Returns a message indicating that the repository is already present instead.
    """
    base_path = Path(target_directory)
    vcs_path = base_path / VCS_DIR_NAME

    if vcs_path.exists():
        return f"Repository already exists in {base_path}"

    vcs_path.mkdir(parents=True, exist_ok=True)
    (vcs_path / "commits").mkdir(parents=True, exist_ok=True)
    (vcs_path / "objects").mkdir(parents=True, exist_ok=True)

    db_path = vcs_path / "index.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute(
        '''
        CREATE TABLE commits (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            message TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            parent_id TEXT
        )
        '''
    )

    cursor.execute(
        '''
        CREATE TABLE blobs (
            hash TEXT PRIMARY KEY,
            size_bytes INTEGER NOT NULL,
            compression_type TEXT NOT NULL
        )
        '''
    )

    cursor.execute(
        '''
        CREATE TABLE tree (
            commit_id TEXT NOT NULL,
            file_path TEXT NOT NULL,
            blob_hash TEXT NOT NULL,
            FOREIGN KEY (commit_id) REFERENCES commits(id),
            FOREIGN KEY (blob_hash) REFERENCES blobs(hash)
        )
        '''
    )

    cursor.execute(
        '''
        CREATE TABLE staging (
            file_path TEXT PRIMARY KEY,
            blob_hash TEXT,
            status TEXT NOT NULL,
            FOREIGN KEY (blob_hash) REFERENCES blobs(hash)
        )
        '''
    )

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


def ensure_commit_schema(repo_path: str) -> None:
    """
    Ensure the commits table supports separate required titles and optional messages.
    """
    
    db_path = get_repo_paths(repo_path)["db_path"]
    if not db_path.exists():
        return

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(commits)")
        columns = cursor.fetchall()
        column_names = [column[1] for column in columns]

        if "title" in column_names and "message" in column_names:
            return

        if column_names != ["id", "message", "timestamp", "parent_id"]:
            raise sqlite3.OperationalError("Unrecognized commits table schema")

        cursor.execute("BEGIN")
        try:
            cursor.execute("ALTER TABLE commits RENAME TO commits_legacy")
            cursor.execute(
                '''
                CREATE TABLE commits (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    message TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    parent_id TEXT
                )
                '''
            )
            cursor.execute(
                '''
                INSERT INTO commits (id, title, message, timestamp, parent_id)
                SELECT id, message, NULL, timestamp, parent_id
                FROM commits_legacy
                '''
            )
            cursor.execute("DROP TABLE commits_legacy")
            conn.commit()
            
        except Exception:
            conn.rollback()
            raise
