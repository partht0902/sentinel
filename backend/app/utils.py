"""Shared utilities used across Sentinel's agent nodes."""


def is_test_file(path: str) -> bool:
    """Returns True if `path` looks like a pytest test file.

    Matches any of:
      - filename starts with "test_" and ends with ".py"
      - filename ends with "_test.py"
      - path contains a "/tests/" or "/test/" directory segment
    """
    normalized = path.replace("\\", "/")
    filename = normalized.rsplit("/", 1)[-1]

    if filename.startswith("test_") and filename.endswith(".py"):
        return True
    if filename.endswith("_test.py"):
        return True

    segments = normalized.split("/")
    if "tests" in segments[:-1] or "test" in segments[:-1]:
        return True

    return False