import hashlib
import sqlite3
import zlib
from pathlib import Path

from vcs_core import VCS_DIR_NAME


def get_blob_data(repo_path: str, file_hash: str) -> bytes:
    """
    Retrieves and decompresses the content of a blob from the VCS repository using its hash.

    Args:
        repo_path (str): The path to the VCS repository.
        file_hash (str): The Blake2b hash of the blob to be retrieved.

    Returns:
        bytes: The original content of the blob after decompression.
    """
    
    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"
    objects_dir = vcs_path / "objects" / file_hash
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT compression_type FROM blobs WHERE hash = ?
    ''', (file_hash,))
    
    result = cursor.fetchone()
    
    if not result:
        raise ValueError(f"Blob with hash {file_hash} not found in database.")
    
    compression_type = result[0]
    blob_path = objects_dir
    
    if compression_type != "zlib":
        raise ValueError(f"Unsupported compression type: {compression_type}")
    
    if not blob_path.exists():
        raise FileNotFoundError(f"Blob file {blob_path} does not exist.")
    
    with open(blob_path, "rb") as f:
        compressed_content = f.read()
    
    if compression_type == "zlib":
        original_content = zlib.decompress(compressed_content)
    else:
        original_content = compressed_content
    
    print("path:", blob_path)
    return original_content

def read_blob(repo_path: str, file_hash: str):
    """
    Reads the content of a blob from the VCS repository using its hash.

    Args:
        repo_path (str): The path to the VCS repository.
        file_hash (str): The Blake2b hash of the blob to be read.
    """
    
    try:
        raw_bytes = get_blob_data(repo_path, file_hash)
        text_content = raw_bytes.decode("utf-8")
        
        print("\n[File Contents:]")
        print(text_content)
        print("\n-----------------------------------")
        
    except Exception as e:
        print(f"Error reading blob: {e}")
        
if __name__ == "__main__":
    repo_path = input("Enter the path to the VCS repository: ")
    file_hash = input("Enter the Blake2b hash of the blob to read: ")
    
    read_blob(repo_path, file_hash)
        