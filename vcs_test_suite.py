import sqlite3
import tempfile
import unittest
from pathlib import Path

from commit_core import create_commit, get_latest_commit
from vcs_core import (VCS_DIR_NAME, get_blob_data, init_repo,
                      read_and_hash_file, store_blob)


class TestVCS(unittest.TestCase):
    
    def setUp(self):
        """
        This runs BEFORE every single test. 
        It sets up a clean, isolated environment.
        """
        
        # 1. Create a temporary directory
        self.test_dir = tempfile.TemporaryDirectory()
        self.repo_path = Path(self.test_dir.name)
        
        # 2. Create a dummy file inside it to test with
        self.dummy_file_path = self.repo_path / "test_code.py"
        self.dummy_content = b"print('Automated testing is awesome!')"
        
        with open(self.dummy_file_path, "wb") as f:
            f.write(self.dummy_content)
            
    def tearDown(self):
        """
        This runs AFTER every single test.
        It cleans up the temporary directory.
        """
        self.test_dir.cleanup()
        
    def test_01_init_repo(self):
        """Tests if the repository initializes correctly."""
        init_repo(str(self.repo_path))
        
        vcs_path = self.repo_path / VCS_DIR_NAME
        
        # Check if the hidden folder, objects folder, and database exist
        self.assertTrue(vcs_path.exists())
        self.assertTrue((vcs_path / "objects").exists())
        self.assertTrue((vcs_path / "index.db").exists())
        
    def test_02_hashing_and_storing(self):
        """Tests reading, hashing, and storing a file."""
        init_repo(str(self.repo_path))
        
        # Extract hash and data
        file_hash, file_data = read_and_hash_file(str(self.dummy_file_path))
        
        # Ensure data was read correctly
        self.assertEqual(file_data, self.dummy_content)
        
        # Store the blob
        store_blob(str(self.repo_path), file_hash, file_data)
        
        # Check if physical file exists in objects folder
        blob_path = self.repo_path / VCS_DIR_NAME / "objects" / file_hash
        self.assertTrue(blob_path.exists())
        
        # Check if the database logged it
        db_path = self.repo_path / VCS_DIR_NAME / "index.db"
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT size_bytes FROM blobs WHERE hash = ?", (file_hash,))
        result = cursor.fetchone()
        conn.close()
        
        self.assertIsNotNone(result)
        self.assertEqual(result[0], len(self.dummy_content))
        
    def test_03_get_blob_data(self):
        """Tests extracting and decompressing a stored blob."""
        init_repo(str(self.repo_path))
        
        # Store the file first
        file_hash, file_data = read_and_hash_file(str(self.dummy_file_path))
        store_blob(str(self.repo_path), file_hash, file_data)
        
        # Retrieve it
        retrieved_data = get_blob_data(str(self.repo_path), file_hash)
        
        # Assert the decompressed data exactly matches the original
        self.assertEqual(retrieved_data, self.dummy_content)
        
if __name__ == "__main__":
    unittest.main(verbosity=2)