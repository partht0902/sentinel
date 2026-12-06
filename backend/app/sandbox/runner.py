"""Ephemeral Docker sandbox for rerunning a single failing pytest test.

Uses the `docker` Python SDK directly (docker.from_env()) rather than shelling out
to the docker CLI.
"""

import os
import shlex
import tempfile
import time
from pathlib import Path

import docker
import requests
from docker.errors import APIError, DockerException, ImageNotFound

from app.config import settings
from app.graph.state import RerunResult
from app.security import PathValidationError, resolve_safe_path, validate_repo_path

TIMEOUT_TAIL_CHARS = 4000


class SandboxError(Exception):
    """Raised for infrastructure-level sandbox failures: the Docker daemon is
    unreachable, the sandbox image is missing, or a container could not be
    created/started/inspected. Callers (e.g. flakiness_prober_node) should catch
    this and turn it into a state update rather than letting it propagate."""


class SandboxRunner:
    def __init__(self, docker_image: str | None = None, timeout_seconds: int | None = None):
        self.docker_image = docker_image or settings.SANDBOX_DOCKER_IMAGE
        self.timeout_seconds = timeout_seconds or settings.SANDBOX_TIMEOUT_SECONDS

        try:
            self._client = docker.from_env()
        except DockerException as e:
            raise SandboxError(f"Could not connect to the Docker daemon: {e}") from e

    @staticmethod
    def _build_command(failing_test: str) -> list[str]:
        """Prefer a repo-local virtualenv's pytest (/repo/.venv/bin/pytest) if
        present inside the container; otherwise fall back to the sandbox image's
        globally installed pytest. Explicitly `cd /repo` first so the pytest
        invocation's relative path resolves correctly regardless of the
        container's working directory at launch."""
        test_arg = shlex.quote(failing_test)
        shell_cmd = (
            "cd /repo && "
            "if [ -x /repo/.venv/bin/pytest ]; then "
            "PYTEST_BIN=/repo/.venv/bin/pytest; else PYTEST_BIN=pytest; fi; "
            f'"$PYTEST_BIN" {test_arg} -q --tb=short'
        )
        return ["/bin/sh", "-c", shell_cmd]

    def run_once(self, repo_path: str, failing_test: str, run_number: int, file_mounts: dict[str, str] | None = None) -> RerunResult:
        failing_test = failing_test.replace("\\", "/")
        try:
            resolved_repo = Path(repo_path).resolve(strict=True)
            if not resolved_repo.is_dir():
                raise SandboxError("Repository path is not a directory.")

            # Enforce ALLOWED_REPOS_ROOT when configured (allow temp worktrees created by base_commit_prober)
            if settings.ALLOWED_REPOS_ROOT:
                temp_root = Path(tempfile.gettempdir()).resolve()
                if not resolved_repo.is_relative_to(temp_root):
                    validate_repo_path(str(resolved_repo), settings.ALLOWED_REPOS_ROOT)

            test_file = failing_test.split("::")[0]
            resolve_safe_path(resolved_repo, test_file)
        except (OSError, PathValidationError) as e:
            raise SandboxError(f"Invalid sandbox path: {e}") from e

        command = self._build_command(failing_test)
        host_repo_path = str(resolved_repo)
        start = time.monotonic()

        volumes = {host_repo_path: {"bind": "/repo", "mode": "ro"}}
        if file_mounts:
            temp_root = Path(tempfile.gettempdir()).resolve()
            for host_path, container_path in file_mounts.items():
                try:
                    resolved_host = Path(host_path).resolve(strict=True)
                    if not resolved_host.is_file() or not resolved_host.is_relative_to(temp_root):
                        raise SandboxError("Mount host path must be a file inside the temporary directory.")
                    if not container_path.startswith("/repo/"):
                        raise SandboxError("Mount container path must reside under /repo/.")
                    rel_container = container_path[len("/repo/"):]
                    resolve_safe_path(resolved_repo, rel_container)
                except (OSError, PathValidationError) as e:
                    raise SandboxError(f"Invalid file mount path: {e}") from e
                volumes[str(resolved_host)] = {"bind": container_path, "mode": "ro"}

        try:
            container = self._client.containers.create(
                image=self.docker_image,
                command=command,
                volumes=volumes,
                working_dir="/repo",
                network_mode="none",
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                mem_limit="512m",
                nano_cpus=1_000_000_000,
                pids_limit=64,
                read_only=True,
                tmpfs={"/tmp": "rw,nosuid,nodev,size=64m"},
            )
        except ImageNotFound as e:
            raise SandboxError(
                f"Sandbox image '{self.docker_image}' not found. Build it first: "
                "docker build -t sentinel-sandbox:latest "
                "-f backend/app/sandbox/Dockerfile.sandbox backend/app/sandbox/"
            ) from e
        except APIError as e:
            raise SandboxError(f"Docker API error while creating sandbox container: {e}") from e
        except DockerException as e:
            raise SandboxError(f"Unexpected Docker error while creating container: {e}") from e

        timed_out = False
        output = ""
        exit_code = 1

        try:
            try:
                container.start()
            except APIError as e:
                raise SandboxError(f"Docker API error while starting sandbox container: {e}") from e

            try:
                wait_result = container.wait(timeout=self.timeout_seconds)
                exit_code = wait_result.get("StatusCode", 1)
            except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError):
                timed_out = True
                try:
                    container.kill()
                except APIError:
                    pass  # already dead/gone — fine, we're tearing it down anyway

            try:
                output = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace")
            except APIError:
                output = ""
        finally:
            try:
                container.remove(force=True)
            except APIError:
                pass  # best-effort cleanup; container may already be gone

        duration = time.monotonic() - start

        if timed_out:
            passed = False
            stdout_tail = (
                f"[sandbox] Test run exceeded timeout of {self.timeout_seconds}s and was killed.\n"
                + output[-TIMEOUT_TAIL_CHARS:]
            )
        else:
            passed = exit_code == 0
            stdout_tail = output[-TIMEOUT_TAIL_CHARS:]

        return RerunResult(
            run_number=run_number,
            passed=passed,
            duration_seconds=duration,
            stdout_tail=stdout_tail,
        )

    def run_n_times(self, repo_path: str, failing_test: str, n: int) -> list[RerunResult]:
        return [self.run_once(repo_path, failing_test, i) for i in range(1, n + 1)]
