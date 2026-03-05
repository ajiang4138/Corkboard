import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from commit_core import create_commit, get_latest_commit
# Import from both of your core files
from vcs_core import VCS_DIR_NAME, init_repo


class TestCommitCore(unittest.TestCase):
    
    def setUp(self):
        """Sets up a clean environment with nested files for commit testing."""
        self.test_dir = tempfile.TemporaryDirectory()
        self.repo_path = Path(self.test_dir.name).resolve()
        
        # Initialize the repository
        init_repo(str(self.repo_path))
        
        # Create a dummy file in the root
        self.file1 = self.repo_path / "main.py"
        self.file1.write_text("print('Hello World')")
        
        # Create a subfolder with another file
        self.subfolder = self.repo_path / "src"
        self.subfolder.mkdir()
        self.file2 = self.subfolder / "utils.py"
        self.file2.write_text("def add(a, b): return a + b")

        # Store the database path for easy access in our tests
        self.db_path = self.repo_path / VCS_DIR_NAME / "index.db"

    def tearDown(self):
        """Cleans up the temporary directory."""
        self.test_dir.cleanup()

    def test_01_initial_commit(self):
        """Tests that the first commit correctly records files and has no parent."""
        commit_msg = "Initial commit"
        commit_id = create_commit(str(self.repo_path), commit_msg)
        
        # Ensure it actually returned a 40-character hash
        self.assertIsInstance(commit_id, str)
        self.assertEqual(len(commit_id), 40)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Check the commits table
        cursor.execute("SELECT message, parent_id FROM commits WHERE id = ?", (commit_id,))
        row = cursor.fetchone()
        
        self.assertIsNotNone(row, "Commit not found in database!")
        self.assertEqual(row[0], commit_msg)
        self.assertIsNone(row[1]) # The first commit should NOT have a parent
        
        # Check the tree table mapping
        cursor.execute("SELECT file_path FROM tree WHERE commit_id = ?", (commit_id,))
        tree_rows = cursor.fetchall()
        
        # We expect exactly 2 files (main.py and src/utils.py)
        self.assertEqual(len(tree_rows), 2)
        
        conn.close()

    def test_02_sequential_commits(self):
        """Tests that a second commit correctly links to the first commit as its parent."""
        # 1. Make the first commit
        first_commit_id = create_commit(str(self.repo_path), "First commit")
        
        # A tiny delay ensures the timestamp is strictly greater for our SQL ORDER BY logic
        time.sleep(0.1) 
        
        # 2. Modify an existing file and add a brand new one
        self.file1.write_text("print('Hello World! This is an update.')")
        file3 = self.repo_path / "readme.md"
        file3.write_text("# My Corkboard Project")
        
        # 3. Make the second commit
        second_commit_id = create_commit(str(self.repo_path), "Second commit")
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 4. Verify the timeline linkage! 
        cursor.execute("SELECT parent_id FROM commits WHERE id = ?", (second_commit_id,))
        row = cursor.fetchone()
        
        self.assertIsNotNone(row)
        # The parent of the second commit MUST be the ID of the first commit
        self.assertEqual(row[0], first_commit_id) 
        
        # 5. Check the tree mapping for the second commit (should have 3 files now)
        cursor.execute("SELECT file_path FROM tree WHERE commit_id = ?", (second_commit_id,))
        tree_rows = cursor.fetchall()
        self.assertEqual(len(tree_rows), 3)
        
        conn.close()

if __name__ == '__main__':
    unittest.main(verbosity=2)