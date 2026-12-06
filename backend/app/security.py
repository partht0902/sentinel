"""Security utilities: path confinement validation and Bearer-token authentication."""

import os
import secrets
from pathlib import Path, PurePosixPath, PureWindowsPath

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

_bearer_scheme = HTTPBearer(auto_error=False)


class PathValidationError(ValueError):
    """Raised when a path fails confinement, traversal, or symlink checks."""


def resolve_safe_path(
    base_dir: str | Path,
    untrusted_path: str,
    *,
    allow_equal: bool = False,
) -> Path:
    """Resolve `untrusted_path` strictly inside `base_dir`.

    Rejects:
      - Empty paths or null bytes
      - Absolute POSIX or Windows paths (including UNC paths and drive letters)
      - Explicit '..' traversal segments
      - Symlinks that resolve outside `base_dir`
    """
    if not untrusted_path or not isinstance(untrusted_path, str):
        raise PathValidationError("Path must be a non-empty string.")
    if "\x00" in untrusted_path:
        raise PathValidationError("Path contains null bytes.")

    # Reject absolute paths on either platform (e.g., /etc/passwd, C:\Windows, \\server\share)
    if (
        untrusted_path.startswith("/")
        or untrusted_path.startswith("\\")
        or PurePosixPath(untrusted_path).is_absolute()
        or PureWindowsPath(untrusted_path).is_absolute()
    ):
        raise PathValidationError("Absolute paths are not permitted.")

    normalized = untrusted_path.replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]
    if not parts and not allow_equal:
        raise PathValidationError("Path must point to a file inside the base directory.")
    if ".." in parts:
        raise PathValidationError("Path traversal ('..') is not permitted.")

    try:
        base_resolved = Path(base_dir).resolve(strict=True)
    except OSError as exc:
        raise PathValidationError("Base directory does not exist.") from exc

    if not base_resolved.is_dir():
        raise PathValidationError("Base path is not a directory.")

    candidate_unres = base_resolved.joinpath(*parts)

    # Check every existing ancestor (and the target itself if it exists) for symlink escapes
    check_path = candidate_unres
    while True:
        if os.path.islink(check_path):
            link_target = check_path.resolve(strict=False)
            if not link_target.is_relative_to(base_resolved):
                raise PathValidationError("Symlink target escapes base directory.")
        if check_path == base_resolved or check_path.parent == check_path:
            break
        check_path = check_path.parent

    candidate_resolved = candidate_unres.resolve(strict=False)
    if not candidate_resolved.is_relative_to(base_resolved):
        raise PathValidationError("Resolved path escapes base directory.")
    if not allow_equal and candidate_resolved == base_resolved:
        raise PathValidationError("Path must not resolve to the base directory itself.")

    return candidate_resolved


def validate_repo_path(repo_path: str, allowed_root: str | None) -> Path:
    """Validate that `repo_path` is an existing directory confined within `allowed_root`.

    Fails closed if `allowed_root` is not configured.
    """
    if not allowed_root:
        raise PathValidationError("ALLOWED_REPOS_ROOT is not configured.")
    if not repo_path or not isinstance(repo_path, str):
        raise PathValidationError("Repository path must be a non-empty string.")
    if "\x00" in repo_path:
        raise PathValidationError("Repository path contains null bytes.")

    try:
        root_resolved = Path(allowed_root).resolve(strict=True)
    except OSError as exc:
        raise PathValidationError("Configured ALLOWED_REPOS_ROOT does not exist.") from exc

    if not root_resolved.is_dir():
        raise PathValidationError("Configured ALLOWED_REPOS_ROOT is not a directory.")

    raw_path = Path(repo_path)
    if raw_path.is_absolute() or PureWindowsPath(repo_path).is_absolute():
        try:
            repo_resolved = raw_path.resolve(strict=True)
        except OSError as exc:
            raise PathValidationError("Repository path does not exist.") from exc
    else:
        repo_resolved = resolve_safe_path(root_resolved, repo_path, allow_equal=True)
        if not repo_resolved.exists():
            raise PathValidationError("Repository path does not exist.")

    if not repo_resolved.is_relative_to(root_resolved):
        raise PathValidationError("Repository path is outside ALLOWED_REPOS_ROOT.")
    if not repo_resolved.is_dir():
        raise PathValidationError("Repository path is not a directory.")

    return repo_resolved


def verify_api_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    """FastAPI dependency enforcing Bearer-token authentication.

    Fails closed with HTTP 401 if API_AUTH_TOKEN is unset, missing, or invalid.
    """
    expected_token = settings.API_AUTH_TOKEN
    if not expected_token or credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not secrets.compare_digest(credentials.credentials, expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return credentials.credentials
