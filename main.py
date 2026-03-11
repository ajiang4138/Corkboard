from push_core import commit_staged, stage_changes
from push_inspect import (view_added_files, view_deleted_files,
                          view_modified_files)
from utils import parse_args
from vcs_core import init_repo


def _print_change_table(rows: list[tuple[str, str]]) -> None:
    """Print staged file changes as a simple table."""

    if not rows:
        print("No staged files found.")
        return

    change_header = "Change"
    path_header = "File Path"

    change_width = max(len(change_header), *(len(change) for change, _ in rows))
    path_width = max(len(path_header), *(len(path) for _, path in rows))

    separator = f"+-{'-' * change_width}-+-{'-' * path_width}-+"
    print(separator)
    print(f"| {change_header:<{change_width}} | {path_header:<{path_width}} |")
    print(separator)
    for change, path in rows:
        print(f"| {change:<{change_width}} | {path:<{path_width}} |")
    print(separator)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        if args.command == "init":
            print(init_repo("."))

        elif args.command == "stage":
            staged = stage_changes(".")

            rows: list[tuple[str, str]] = []
            rows.extend(("added", path) for path, _ in staged["added"])
            rows.extend(("modified", path) for path, _ in staged["modified"])
            rows.extend(("deleted", path) for path, _ in staged["deleted"])

            _print_change_table(rows)

        elif args.command == "commit":
            commit_id = commit_staged(".", args.message)
            print(f"Created commit: {commit_id}")

        elif args.command == "view":
            selected = []
            if args.all:
                selected = ["added", "modified", "deleted"]
            if args.added:
                selected.append("added")
            if args.modified:
                selected.append("modified")
            if args.deleted:
                selected.append("deleted")

            if not selected:
                selected = ["added", "modified", "deleted"]

            rows: list[tuple[str, str]] = []
            if "added" in selected:
                rows.extend(("added", path) for path in view_added_files("."))
            if "modified" in selected:
                rows.extend(("modified", path) for path in view_modified_files("."))
            if "deleted" in selected:
                rows.extend(("deleted", path) for path in view_deleted_files("."))

            _print_change_table(rows)

        return 0

    except Exception as exc:
        print(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
