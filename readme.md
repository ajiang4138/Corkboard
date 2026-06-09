# TODO
- Expand the diff view with richer formatting and commit-by-commit file browsing.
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

# GUI Development
After the backend was developed, I used ChatGPT (and other resources, but mostly ChatGPT) to develop a frontend for the system. I do plan on building it myself in the future, but for the moment, I wanted a way to interact with the backend I had created without building CLI tools.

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