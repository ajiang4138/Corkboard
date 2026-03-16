# Introduction
The purpose corkboard was to develop a git-like VCS that ran locally on your system, storing your history without the need to upload to and external server.
This project idea stemmed from the restriction that Github has, where files larger than 50 mb could not be committed without accessing GitLFS, which is very expensive
for a student. As a student that interacts with machine learning models often, I like to keep all my models, and as such, having a local VCS would bypass the paywall
while allowing me to still be able to save my work. 

# vcs_core and vcs_inspect
vcs_core.py is the file that initiates the corkboard control into the folder. It will create the directory, the SQLite3 database, and an objects folder to store the blobs. 

The created tables are:
- commits: stores stores commit metadata, including commit ID, message,
    timestamp, and parent commit ID.
- blobs: stores metadata for file objects, including their Blake2b hash,
    uncompressed size, and compression type.
- tree: maps commits to file paths and blob hashes, representing the
    snapshot of files for each commit.
- staging: 

# How to Use

