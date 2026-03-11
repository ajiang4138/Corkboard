# Corkboard File & Function Reference

## `push_core.py`

### `get_latest_commit(cursor)`
- Purpose: Returns the latest commit ID from the `commits` table (or `None` if no commits exist).

### `create_commit(repo_path, message)`
- Purpose: Creates a full snapshot-style commit by hashing/storing files, creating commit metadata, and writing tree entries.

### `_get_repo_paths(repo_path)`
- Purpose: Resolves and validates repository paths (`repo_base`, `.corkboard`, `index.db`) for commit/staging operations.

### `_list_trackable_files(repo_base)`
- Purpose: Recursively collects trackable files from the working tree while skipping VCS internals, hidden files, and cache files.

### `_load_latest_tree_map(db_path)`
- Purpose: Builds a `{file_path: blob_hash}` map for the latest commit’s tree.

### `_classify_worktree_changes(files_in_worktree, last_tree_map, repo_base)`
- Purpose: Compares working-tree files to the latest tree and classifies changes as added/modified/deleted/unchanged, storing new blobs when needed.

### `_save_staging_entries(db_path, added, modified, deleted)`
- Purpose: Recreates/updates the `staging` table with current staged actions.

### `stage_changes(repo_path)`
- Purpose: Runs change detection against the latest commit, stores needed blobs, writes staging rows, and returns categorized change lists.

### `_read_staged_entries(cursor)`
- Purpose: Reads staged rows (`file_path`, `blob_hash`, `action`) from the `staging` table.

### `_apply_staged_changes_to_tree(cursor, parent_id, staged)`
- Purpose: Creates the next commit tree by applying staged add/modify/delete operations to the parent tree.

### `_save_commit_and_tree(cursor, commit_id, message, timestamp, parent_id, new_tree)`
- Purpose: Inserts the commit row and all associated tree rows into the database.

### `_clear_staging_entries(cursor)`
- Purpose: Removes all rows from the `staging` table after a successful staged commit.

### `commit_staged(repo_path, message)`
- Purpose: Creates a new commit from staged entries, writes commit/tree data, clears staging, and returns the new commit ID.

## `vcs_core.py`

### `init_repo(target_directory)`
- Purpose: Initializes a `.corkboard` repository structure and SQLite schema (`commits`, `blobs`, `tree`).

### `read_and_hash_file(file_path)`
- Purpose: Reads file bytes and returns a Blake2b hash with raw content.

### `store_blob(repo_path, file_hash, content)`
- Purpose: Compresses/stores blob content under `.corkboard/objects` and records blob metadata in the database.

### `prune_unreferenced_blobs(repo_path, delete_files=True)`
- Purpose: Removes blob records (and optionally object files) that are no longer referenced by any tree entries.

## `vcs_inspect.py`

### `get_blob_data(repo_path, file_hash)`
- Purpose: Validates blob metadata, loads compressed blob content from disk, and returns decompressed bytes.

### `read_blob(repo_path, file_hash)`
- Purpose: Convenience CLI helper that fetches blob bytes, decodes as UTF-8 text, and prints the file contents.

## `pull_core.py`

### `_get_repo_paths(repo_path)`
- Purpose: Resolves and validates repository paths (`repo_base`, `.corkboard`, `index.db`) for pull operations.

### `_get_tree_map_for_commit(cursor, commit_id)`
- Purpose: Loads a `{file_path: blob_hash}` map for a specific commit after validating it exists.

### `pull_commit(repo_path, commit_id=None, clean=True)`
- Purpose: Restores the working tree from a target commit (or latest commit), writing tracked files and optionally cleaning files removed in the target snapshot.

### `_remove_empty_parent_directories(path, stop_at)`
- Purpose: Removes empty directories left behind after cleanup while stopping at the repository root.