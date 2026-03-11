import argparse


def build_parser() -> argparse.ArgumentParser:
    """Build and return a minimal Corkboard CLI argument parser."""

    parser = argparse.ArgumentParser(
        prog="corkboard",
        description="Corkboard CLI initialization.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Initialize Corkboard in the current folder")

    subparsers.add_parser(
        "stage",
        help="Stage current working tree changes",
    )

    commit_parser = subparsers.add_parser(
        "commit",
        help="Commit currently staged files",
    )
    commit_parser.add_argument(
        "-m",
        "--message",
        default="Manual commit",
        help="Commit message (default: Manual commit)",
    )

    view_parser = subparsers.add_parser(
        "view",
        help="View staged file changes",
    )
    view_parser.add_argument(
        "--all",
        action="store_true",
        help="Show all staged added, modified, and deleted files",
    )
    view_parser.add_argument(
        "--added",
        action="store_true",
        help="Show staged added files",
    )
    view_parser.add_argument(
        "--modified",
        action="store_true",
        help="Show staged modified files",
    )
    view_parser.add_argument(
        "--deleted",
        action="store_true",
        help="Show staged deleted files",
    )

    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for Corkboard CLI."""

    return build_parser().parse_args(argv)
