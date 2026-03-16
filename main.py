from vcs_core import init_repo
from vcs_snapshot import add_file, commit_staged, get_status

print(init_repo("test_repo"))

with open("test_repo/hello.txt", "w", encoding="utf-8") as f:
    f.write("Hello Corkboard\n")

print(get_status("test_repo"))
print(add_file("test_repo", "hello.txt"))
print(get_status("test_repo"))

commit_id = commit_staged("test_repo", "Initial commit")
print("Committed:", commit_id)

print(get_status("test_repo"))