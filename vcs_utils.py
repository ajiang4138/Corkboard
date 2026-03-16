import hashlib
import sqlite3
import zlib
from pathlib import Path

from vcs_core import VCS_DIR_NAME


def read_and_hash_file(file_path: str) -> tuple[str, bytes]:
    """
    Read a file from disk and compute its Blake2b content hash.

    This function opens the specified file in binary mode, reads its full
    contents into memory, and computes a Blake2b hash of the raw bytes. The
    hash can be used as a stable identifier for the file's content in the
    repository object store.

    Args:
        file_path (str):
            Path to the file that should be read and hashed.

    Returns:
        tuple[str, bytes]:
            A tuple containing:
            - the hexadecimal Blake2b hash of the file contents
            - the raw file contents as bytes

    Raises:
        FileNotFoundError:
            If the given file does not exist.
        PermissionError:
            If the file cannot be opened due to insufficient permissions.
        OSError:
            If another I/O-related error occurs while reading the file.
    """
    target_file = Path(file_path)
    
    with open(target_file, "rb") as f:
        content = f.read()
        
    file_hash = hashlib.blake2b(content).hexdigest()
    
    return file_hash, content 

def store_blob(repo_path: str, file_hash: str, content: bytes) -> str:
    """
    Compress and store a blob object in the repository.

    This function stores file content in the repository's object store using
    its Blake2b hash as the filename. The content is compressed with zlib
    before being written to disk. A corresponding metadata entry is also added
    to the `blobs` table in the SQLite index database.

    If a blob file with the same hash already exists, the file is not written
    again. Likewise, the database insert uses `INSERT OR IGNORE` so duplicate
    metadata rows are avoided.

    Args:
        repo_path (str):
            Path to the repository root directory containing `.corkboard`.
        file_hash (str):
            Blake2b hash of the content, used as the blob identifier.
        content (bytes):
            Original uncompressed file contents.

    Returns:
        str:
            The blob hash, which uniquely identifies the stored object.

    Side Effects:
        - Writes a compressed blob file to `.corkboard/objects/`.
        - Inserts blob metadata into the `blobs` SQLite table.

    Raises:
        sqlite3.Error:
            If inserting blob metadata into the database fails.
        OSError:
            If writing the blob file fails.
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

def get_blob_data(repo_path: str, file_hash: str) -> bytes:
    """
    Retrieve and decompress a blob object from the repository.

    This function looks up the blob's compression type in the repository's
    SQLite index, locates the corresponding object file in the object store,
    and returns the original uncompressed content as bytes.

    At present, only blobs compressed with `zlib` are supported. If the blob
    metadata references another compression type, the function raises an error.

    Args:
        repo_path (str):
            Path to the repository root directory containing `.corkboard`.
        file_hash (str):
            Blake2b hash identifying the blob to retrieve.

    Returns:
        bytes:
            The original uncompressed blob contents.

    Raises:
        ValueError:
            If the blob hash is not found in the database.
        ValueError:
            If the blob's compression type is unsupported.
        FileNotFoundError:
            If the blob metadata exists but the object file is missing.
        sqlite3.Error:
            If the database query fails.
        zlib.error:
            If the blob file cannot be decompressed successfully.
    """
    
    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"
    blob_path = vcs_path / "objects" / file_hash
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT compression_type FROM blobs WHERE hash = ?
    ''', (file_hash,))
    
    result = cursor.fetchone()
    conn.close()
    
    if not result:
        raise ValueError(f"Blob with hash {file_hash} not found in database.")
    
    compression_type = result[0]
    
    if compression_type != "zlib":
        raise ValueError(f"Unsupported compression type: {compression_type}")
    
    if not blob_path.exists():
        raise FileNotFoundError(f"Blob file {blob_path} does not exist.")
    
    with open(blob_path, "rb") as f:
        compressed_content = f.read()
    
    return zlib.decompress(compressed_content)

def prune_unreferenced_blobs(repo_path: str, delete_files: bool = True) -> list[str]:
    """
    Remove blob metadata entries that are no longer referenced by any tree entry.

    This function identifies blob hashes in the `blobs` table that do not
    appear in the `tree` table, meaning they are not associated with any stored
    commit snapshot. These orphaned blobs are deleted from the database, and
    optionally their corresponding object files are also removed from disk.

    The pruning process uses an exclusive SQLite transaction to reduce the risk
    of concurrent modifications while orphan detection and deletion are in
    progress.

    Args:
        repo_path (str):
            Path to the repository root directory containing `.corkboard`.
        delete_files (bool, optional):
            If True, also delete the corresponding blob files from the
            `.corkboard/objects/` directory after removing database entries.
            Defaults to True.

    Returns:
        list[str]:
            A list of blob hashes that were identified as unreferenced and
            removed from the database.

    Side Effects:
        - Deletes rows from the `blobs` table.
        - Optionally deletes blob files from disk.

    Raises:
        sqlite3.Error:
            If a database transaction fails.
        OSError:
            May propagate if file deletion fails for reasons other than the file
            not existing.
    """

    repo_base = Path(repo_path).resolve()
    vcs_path = repo_base / VCS_DIR_NAME
    db_path = vcs_path / "index.db"
    objects_dir = vcs_path / "objects"

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    orphan_hashes: list[str] = []

    try:
        # Ensure foreign keys are enforced if used elsewhere
        cursor.execute("PRAGMA foreign_keys = ON")
        # Use an exclusive transaction to prevent concurrent modifications during pruning
        cursor.execute("BEGIN EXCLUSIVE")

        # Find blobs not referenced by any tree entry
        cursor.execute(
            "SELECT hash FROM blobs WHERE hash NOT IN (SELECT blob_hash FROM tree)"
        )
        rows = cursor.fetchall()
        orphan_hashes = [r[0] for r in rows]

        if not orphan_hashes:
            conn.commit()
            return []

        # Remove DB rows for these orphans inside the transaction
        cursor.executemany("DELETE FROM blobs WHERE hash = ?", ((h,) for h in orphan_hashes))
        conn.commit()

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # Remove the physical files after DB changes
    if delete_files:
        for h in orphan_hashes:
            try:
                path = objects_dir / h
                path.unlink()
            except FileNotFoundError:
                pass

    return orphan_hashes