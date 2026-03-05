import hashlib
import sqlite3
import zlib
from pathlib import Path

# TODO: let users choose directory to store vcs data, default to .myvcs in current directory
VCS_DIR_NAME = ".corkboard"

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
    (vcs_path / "objects").mkdir()
    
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

def read_and_hash_file(file_path: str) -> tuple[str, bytes]:
    """
    Reads the content of a file, computes its Blake2b hash, and compresses the content.
    
    args:
        file_path (str): The path to the file to be read and hashed.
    returns:
        tuple[str, bytes]: A tuple containing the Blake2b hash of the file content and the compressed content.
    """
    
    target_file = Path(file_path)
    
    with open(target_file, "rb") as f:
        content = f.read()
        
    file_hash = hashlib.blake2b(content).hexdigest()
    
    return file_hash, content

def store_blob(repo_path: str, file_hash: str, content: bytes) -> str:
    """
    Stores the compressed content of a file in the VCS repository under the blobs directory.

    Args:
        repo_path (str): The path to the VCS repository.
        file_hash (str): The Blake2b hash of the file content.
        content (bytes): The original content of the file to be stored.
        
    returns:
        str: file_hash: The Blake2b hash of the file content, which serves as the identifier for the blob in the repository.
    """
    
    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"
    objects_dir = vcs_path / "objects"
    
    compressed_content = zlib.compress(content)
    size_bytes = len(content)
    
    blob_path = objects_dir / file_hash
    
    if not blob_path.exists():
        objects_dir.mkdir(exist_ok=True)
        with open(blob_path, "wb") as f:
            f.write(compressed_content)
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
        INSERT OR IGNORE INTO blobs (hash, size_bytes, compression_type)
        VALUES (?, ?, ?)
    ''', (file_hash, size_bytes, "zlib"))
    
    conn.commit()
    conn.close()
    
    return file_hash
    

if __name__ == "__main__":
    
    # TESTING
    print(init_repo("."))
    
    test_file = Path("test_files/test_script.py")
    
    # 2. Extract the hash and data
    my_hash, my_data = read_and_hash_file(test_file)
    print(f"Calculated Hash: {my_hash}")
    
    # 3. Store the blob using the extracted data
    store_blob(".", my_hash, my_data)
    print("Blob successfully stored in the database and objects folder.")