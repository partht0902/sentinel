"""Git evidence gathering for Sentinel — shells out to the `git` CLI via subprocess
(no GitPython or other git library dependency)."""

import re
import subprocess

from app.graph.state import GitCommitInfo, GitEvidence
from app.utils import is_test_file

# Control characters used to delimit git log output robustly, regardless of git's
# own blank-line conventions around --name-only output. These are vanishingly
# unlikely to appear in commit messages/authors, so splitting on them is safe.
_RECORD_SEP = "\x01"   # marks the start of each commit record
_HEADER_END = "\x02"   # marks the end of the header fields, before the file list
_FIELD_SEP = "\x1f"    # separates sha/author/date/message within the header

_PRETTY_FORMAT = f"{_RECORD_SEP}%H{_FIELD_SEP}%an{_FIELD_SEP}%ad{_FIELD_SEP}%B{_HEADER_END}"

_DIFF_GIT_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")
_PLUS_LINE_RE = re.compile(r"^\+\+\+ b/(.+)$")


class GitEvidenceError(Exception):
    """Raised when git itself is unavailable, or repo_path isn't a valid git repo."""


def _run_git(repo_path: str, args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", repo_path, *args],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as e:
        raise GitEvidenceError("git executable not found on PATH.") from e

    if result.returncode != 0:
        stderr = result.stderr.strip()
        raise GitEvidenceError(
            f"git command failed (args={args!r}) in repo '{repo_path}': {stderr}"
        )

    return result.stdout


def get_recent_commits(repo_path: str, file_path: str, limit: int) -> list[GitCommitInfo]:
    """Returns up to `limit` most recent commits touching `file_path`, most recent
    first. Returns an empty list if the file has no git history. Raises
    GitEvidenceError if git is unavailable or repo_path isn't a valid git repo."""
    output = _run_git(
        repo_path,
        [
            "log",
            "-n",
            str(limit),
            "--name-only",
            "--date=iso-strict",
            f"--pretty=format:{_PRETTY_FORMAT}",
            "--",
            file_path,
        ],
    )

    if not output.strip():
        return []

    commits: list[GitCommitInfo] = []
    # output.split(_RECORD_SEP)[0] is empty/noise (nothing precedes the first record).
    for chunk in output.split(_RECORD_SEP)[1:]:
        header, _, files_blob = chunk.partition(_HEADER_END)
        sha, author, date, message = header.split(_FIELD_SEP, 3)
        files_changed = [line.strip() for line in files_blob.splitlines() if line.strip()]
        commits.append(
            GitCommitInfo(
                sha=sha,
                author=author,
                date=date,
                message=message,
                files_changed=files_changed,
            )
        )

    return commits


def extract_changed_files_from_diff(diff_text: str) -> list[str]:
    """Parses a unified diff and returns the deduplicated list of file paths it
    touches, in first-seen order. Reads `diff --git a/<path> b/<path>` header lines
    (primary source), falling back to `+++ b/<path>` lines for anything those miss."""
    files: list[str] = []
    seen: set[str] = set()

    for line in diff_text.splitlines():
        path = None

        m = _DIFF_GIT_RE.match(line)
        if m:
            path = m.group(2)
        else:
            m2 = _PLUS_LINE_RE.match(line)
            if m2:
                path = m2.group(1)

        if not path or path == "/dev/null":
            continue

        if path not in seen:
            seen.add(path)
            files.append(path)

    return files


def gather_evidence(
    repo_path: str, failing_test: str, current_diff: str, commit_limit: int
) -> GitEvidence:
    """Orchestrates git evidence collection for one failing test + diff."""
    test_file_path = failing_test.split("::")[0]

    test_file_recent_commits = get_recent_commits(repo_path, test_file_path, commit_limit)

    changed_files = extract_changed_files_from_diff(current_diff)
    source_files = [f for f in changed_files if not is_test_file(f)]

    source_file_recent_commits = {
        f: get_recent_commits(repo_path, f, commit_limit) for f in source_files
    }

    diff_touches_test_file = test_file_path in changed_files
    diff_touches_source_files = len(source_files) > 0

    return GitEvidence(
        test_file_path=test_file_path,
        test_file_recent_commits=test_file_recent_commits,
        source_files=source_files,
        source_file_recent_commits=source_file_recent_commits,
        current_diff=current_diff,
        diff_touches_test_file=diff_touches_test_file,
        diff_touches_source_files=diff_touches_source_files,
    )