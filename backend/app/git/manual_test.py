"""Standalone CLI for exercising gather_evidence() against a real repo with actual
git history, bypassing the LangGraph node wrapper entirely.

Usage:
    python -m app.git.manual_test <repo_path> <failing_test_node_id> <path_to_diff_file>

Example:
    git diff > /tmp/diff.txt
    python -m app.git.manual_test /path/to/repo tests/test_foo.py::test_bar /tmp/diff.txt
"""

import argparse
import sys

from app.config import settings
from app.git.evidence import GitEvidenceError, gather_evidence


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manually run the Sentinel git evidence gatherer against a real repo."
    )
    parser.add_argument("repo_path", help="Path to the git repo under test")
    parser.add_argument(
        "failing_test", help="pytest node id, e.g. tests/test_foo.py::test_bar"
    )
    parser.add_argument("diff_file", help="Path to a text file containing a unified diff")
    args = parser.parse_args()

    try:
        with open(args.diff_file, "r") as f:
            current_diff = f.read()
    except OSError as e:
        print(f"Could not read diff file '{args.diff_file}': {e}", file=sys.stderr)
        return 1

    try:
        evidence = gather_evidence(
            repo_path=args.repo_path,
            failing_test=args.failing_test,
            current_diff=current_diff,
            commit_limit=settings.GIT_EVIDENCE_COMMIT_LIMIT,
        )
    except GitEvidenceError as e:
        print(f"GIT ERROR: {e}", file=sys.stderr)
        return 1

    def _print_commits(commits, indent="    ") -> None:
        for c in commits:
            print(f"{indent}{c['sha'][:8]}  {c['date']}  {c['author']}: {c['message']}")

    print(f"Test file path:          {evidence['test_file_path']}")
    print(f"Test file commits found: {len(evidence['test_file_recent_commits'])}")
    _print_commits(evidence["test_file_recent_commits"])

    print(f"\nSource files touched by diff ({len(evidence['source_files'])}):")
    for f in evidence["source_files"]:
        commits = evidence["source_file_recent_commits"].get(f, [])
        print(f"  - {f}  ({len(commits)} recent commit(s))")
        _print_commits(commits, indent="      ")

    print(f"\ndiff_touches_test_file:    {evidence['diff_touches_test_file']}")
    print(f"diff_touches_source_files: {evidence['diff_touches_source_files']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())