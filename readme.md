# NOTES
- gui_basetkinter.py is severely outdated. For best results, please use gui_customtkinter.py
    - If running on personal device, ensure that ```customtkinter``` is installed on your system.

# TODO
- Implement a `diff` read system to display in the GUI.
- Implement branching
- Implement data chunking for larger files.
- Implement CLI tools
- Expand on untracked files, so that the system does not interact with items in the untracked list.

# Introduction
The purpose of Corkboard was to develop a git-like VCS that ran locally on a system, storing project history without needing to upload anything to an external server.
This project idea stemmed from the restrictions that GitHub has, where files larger than 50 MB cannot be committed without using Git LFS, which can become expensive
for a student. As a student who works with machine learning models often, I like to keep all of my models, and because of that, having a local VCS would bypass that limitation
while still allowing me to save and track my work over time.

I also wanted to use this project as a way to learn a bit more about hashing and databasing.

# vcs_core and vcs_inspect
`vcs_core.py` is the file that initializes Corkboard control inside a folder. It creates the hidden Corkboard directory, the SQLite3 database, and an `objects` folder to store blobs.

The created tables are:
- `commits`: stores commit metadata, including commit ID, message, timestamp, and parent commit ID.
- `blobs`: stores metadata for file objects, including their Blake2b hash, uncompressed size, and compression type.
- `tree`: maps commits to file paths and blob hashes, representing the snapshot of files for each commit.
- `staging`: stores the files currently staged for the next commit, including their path, blob hash, and status.

`vcs_inspect.py` was created to read blob data that had already been stored in the repository. This was mostly a testing file, as it allowed me to verify that file contents were actually being
stored and restored correctly.

# vcs_utils
`vcs_utils.py` contains utility functions for working with file contents and blob storage. This includes: reading and hashing files (with Blake2b), storing compressed blobs in
the objects directory, retrieving blob contents, and pruning blobs that are no longer referenced.

# vcs_snapshot
`vcs_snapshot.py` is the file that handles the working directory, the staging area, commit snapshots, and repository comparisons.

Some of the main features added in this file were:
- reading the current HEAD commit
- loading the snapshot of a commit from the `tree` table
- reading staged entries from the `staging` table
- scanning the working directory and hashing files
- comparing committed, staged, and working versions of files
- staging files with `add`
- unstaging files with `reset`
- creating new commit snapshots
- restoring the working tree to match a previous commit

# GUI Development
After the backend was developed, I used ChatGPT (and other resources, but mostly ChatGPT) to develop a frontend for the system. I do plan on building it myself in the future, but for the moment 
I wanted a way to interact with the backend I had created without building CLI tools.

The GUI allows the user to:
- select a directory
- initialize Corkboard in that directory
- inspect the current repository status
- open a dedicated commit history tab
- view the files changed in a selected commit
- restore the working directory to match a selected commit

# How to Use
To use Corkboard, the user first selects or creates a project directory and initializes the repository. This creates the hidden `.corkboard` folder and the SQLite database.

A typical workflow looks like this:
1. Initialize Corkboard in a folder.
2. Create or modify files in the working directory.
3. Use `status` to inspect which files are untracked, staged, or modified.
4. Use `add` to stage files for the next commit.
5. Use `commit` to create a new project snapshot.
6. Open commit history to inspect previous versions.
7. Use restore functionality to rewrite the working directory to match a previous commit if needed.

In the GUI version, these same actions can be performed through the directory selector, status tab, and commit history tab.

# Thoughts
Overall, Corkboard was a useful project because it let me combine a bunch of different concepts into one application.
It started as a way to solve a practical problem for myself, but it became a much better learning experience than I expected.

Although Corkboard is most likely never going to be a replacement for Git, it does have many of the core ideas that make version control work, so I would consider it a success. 