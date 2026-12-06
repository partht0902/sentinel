import os
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.agents.sandbox_verifier import sandbox_verifier_node
from app.config import Settings, settings
from app.db.session import get_db
from app.graph.execution import _sanitize_error_message
from app.main import app
from app.sandbox.runner import SandboxError, SandboxRunner
from app.security import PathValidationError, resolve_safe_path, validate_repo_path


# ---------------------------------------------------------------------------
# 1. Path Traversal & Confinement Tests
# ---------------------------------------------------------------------------

def test_resolve_safe_path_rejects_dotdot_traversal(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(PathValidationError):
        resolve_safe_path(repo, "../../.env")


@pytest.mark.parametrize(
    "bad_path",
    [
        "C:\\Windows\\System32\\drivers\\etc\\hosts",
        "C:/Users/alice/project/backend/.env",
        "\\\\server\\share\\secret.txt",
    ],
)
def test_resolve_safe_path_rejects_windows_absolute_paths(tmp_path, bad_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(PathValidationError):
        resolve_safe_path(repo, bad_path)


@pytest.mark.parametrize(
    "bad_path",
    [
        "/etc/passwd",
        "/repo/../../etc/passwd",
        "/tmp/evil.py",
    ],
)
def test_resolve_safe_path_rejects_linux_absolute_paths(tmp_path, bad_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(PathValidationError):
        resolve_safe_path(repo, bad_path)


def test_resolve_safe_path_rejects_symlink_escape(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_secret = tmp_path / "secret.env"
    outside_secret.write_text("SECRET=123", encoding="utf-8")

    escape_link = repo / "leak.py"
    try:
        os.symlink(outside_secret, escape_link)
    except OSError:
        # Windows without Developer Mode / admin privileges may disallow os.symlink;
        # verify the symlink-escape guard via mocked os.path.islink + Path.resolve.
        with patch("app.security.os.path.islink", return_value=True), patch.object(
            Path, "resolve", side_effect=[repo.resolve(), outside_secret.resolve()]
        ):
            with pytest.raises(PathValidationError, match="Symlink"):
                resolve_safe_path(repo, "leak.py")
        return

    with pytest.raises(PathValidationError):
        resolve_safe_path(repo, "leak.py")


def test_resolve_safe_path_allows_valid_relative_paths(tmp_path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    target = repo / "tests" / "test_app.py"
    target.write_text("def test_ok(): pass\n", encoding="utf-8")

    resolved = resolve_safe_path(repo, "tests/test_app.py")
    assert resolved == target.resolve()


def test_validate_repo_path_enforces_allowed_root(tmp_path):
    allowed_root = tmp_path / "allowed"
    allowed_root.mkdir()
    valid_repo = allowed_root / "my_repo"
    valid_repo.mkdir()
    outside_repo = tmp_path / "outside"
    outside_repo.mkdir()

    assert validate_repo_path(str(valid_repo), str(allowed_root)) == valid_repo.resolve()

    with pytest.raises(PathValidationError):
        validate_repo_path(str(outside_repo), str(allowed_root))

    with pytest.raises(PathValidationError):
        validate_repo_path(str(valid_repo), None)


def test_sandbox_verifier_rejects_malicious_llm_file_path(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    secret = tmp_path / ".env"
    secret.write_text("OPENROUTER_API_KEY=secret", encoding="utf-8")

    state = {
        "repo_path": str(repo),
        "failing_test": "tests/test_x.py::test_y",
        "retry_count": 0,
        "rerun_results": [],
        "proposed_fix": {
            "modifications": [
                {
                    "file_path": "../.env",
                    "search_string": "secret",
                    "replace_string": "pwned",
                }
            ],
            "explanation": "malicious",
        },
    }

    with patch("app.agents.sandbox_verifier.SandboxRunner") as mock_runner:
        result = sandbox_verifier_node(state)
        mock_runner.assert_not_called()

    assert result["status"] == "proposing_fix"
    assert "Path" in result["rerun_results"][0]["stdout_tail"] or "traversal" in result["rerun_results"][0]["stdout_tail"].lower()


# ---------------------------------------------------------------------------
# 2. API Authentication & Authorization Tests
# ---------------------------------------------------------------------------

def _override_db():
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = None
    yield mock_db


def test_health_is_public(monkeypatch):
    monkeypatch.setattr(settings, "API_AUTH_TOKEN", "super-secret-token")
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("POST", "/analyze", {"repo_path": "x", "failing_test": "t.py::t", "current_diff": "", "stack_trace": ""}),
        ("GET", f"/runs/{uuid.uuid4()}", None),
        ("POST", f"/approve/{uuid.uuid4()}", {"decision": "approved"}),
    ],
)
def test_protected_endpoints_require_valid_bearer_token(monkeypatch, method, path, body):
    monkeypatch.setattr(settings, "API_AUTH_TOKEN", "super-secret-token")
    client = TestClient(app)

    # Missing header -> 401
    res_missing = client.request(method, path, json=body)
    assert res_missing.status_code == 401

    # Invalid token -> 401
    res_bad = client.request(method, path, json=body, headers={"Authorization": "Bearer wrong-token"})
    assert res_bad.status_code == 401

    # Wrong scheme -> 401
    res_scheme = client.request(method, path, json=body, headers={"Authorization": "Basic abc"})
    assert res_scheme.status_code == 401

    # Fail closed when API_AUTH_TOKEN is unset -> 401
    monkeypatch.setattr(settings, "API_AUTH_TOKEN", "")
    res_unset = client.request(method, path, json=body, headers={"Authorization": "Bearer super-secret-token"})
    assert res_unset.status_code == 401


def test_analyze_rejects_disallowed_repo_and_traversal_test(monkeypatch, tmp_path):
    allowed_root = tmp_path / "allowed"
    allowed_root.mkdir()
    valid_repo = allowed_root / "repo"
    valid_repo.mkdir()
    outside_repo = tmp_path / "outside"
    outside_repo.mkdir()

    monkeypatch.setattr(settings, "API_AUTH_TOKEN", "super-secret-token")
    monkeypatch.setattr(settings, "ALLOWED_REPOS_ROOT", str(allowed_root))
    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer super-secret-token"}

        # Repo outside ALLOWED_REPOS_ROOT -> 400
        res_outside = client.post(
            "/analyze",
            headers=headers,
            json={
                "repo_path": str(outside_repo),
                "failing_test": "tests/test_a.py::test_b",
                "current_diff": "",
                "stack_trace": "",
            },
        )
        assert res_outside.status_code == 400

        # Traversal in failing_test -> 400
        res_trav = client.post(
            "/analyze",
            headers=headers,
            json={
                "repo_path": str(valid_repo),
                "failing_test": "../../.env::test_b",
                "current_diff": "",
                "stack_trace": "",
            },
        )
        assert res_trav.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_authorized_run_lookup_reaches_handler(monkeypatch):
    monkeypatch.setattr(settings, "API_AUTH_TOKEN", "super-secret-token")
    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        res = client.get(
            f"/runs/{uuid.uuid4()}",
            headers={"Authorization": "Bearer super-secret-token"},
        )
        assert res.status_code == 404
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 3. Docker Sandbox Hardening & Error Sanitization & CORS Tests
# ---------------------------------------------------------------------------

def test_sandbox_runner_applies_hardening_and_cleans_up(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_ok.py").write_text("def test_x(): pass\n", encoding="utf-8")

    monkeypatch.setattr(settings, "ALLOWED_REPOS_ROOT", str(tmp_path))

    mock_container = MagicMock()
    mock_container.wait.return_value = {"StatusCode": 0}
    mock_container.logs.return_value = b"1 passed"

    mock_client = MagicMock()
    mock_client.containers.create.return_value = mock_container

    with patch("app.sandbox.runner.docker.from_env", return_value=mock_client):
        runner = SandboxRunner()
        res = runner.run_once(str(repo), "tests/test_ok.py::test_x", 1)

    assert res["passed"] is True
    kwargs = mock_client.containers.create.call_args.kwargs
    assert kwargs["network_mode"] == "none"
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["security_opt"] == ["no-new-privileges:true"]
    assert kwargs["mem_limit"] == "512m"
    assert kwargs["pids_limit"] == 64
    assert kwargs["read_only"] is True
    assert "/tmp" in kwargs["tmpfs"]
    mock_container.remove.assert_called_once_with(force=True)


def test_sandbox_runner_rejects_traversal_failing_test(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setattr(settings, "ALLOWED_REPOS_ROOT", str(tmp_path))

    with patch("app.sandbox.runner.docker.from_env", return_value=MagicMock()):
        runner = SandboxRunner()
        with pytest.raises(SandboxError):
            runner.run_once(str(repo), "../../.env::test_x", 1)


def test_sanitize_error_message_hides_internal_details():
    msg = _sanitize_error_message("Docker API error at C:\\Users\\alice\\secret\\repo with key sk-or-v1-abc")
    assert "alice" not in msg
    assert "sk-or-v1" not in msg
    assert msg.startswith("SANDBOX_ERROR:")


def test_cors_validator_rejects_wildcard():
    with pytest.raises(ValueError):
        Settings(
            DATABASE_URL="postgresql://u:p@localhost:5432/db",
            OPENROUTER_API_KEY="placeholder",
            CORS_ALLOWED_ORIGINS="*",
        )


def test_frontend_client_does_not_expose_auth_token():
    repo_root = Path(__file__).resolve().parents[2]
    frontend_root = repo_root / "frontend"
    env_example = (frontend_root / ".env.local.example").read_text(encoding="utf-8")
    assert "NEXT_PUBLIC_API_AUTH_TOKEN" not in env_example

    client_files = [
        frontend_root / "lib" / "api.ts",
        *frontend_root.glob("components/*.tsx"),
        *frontend_root.glob("app/**/page.tsx"),
    ]
    for fpath in client_files:
        text = fpath.read_text(encoding="utf-8")
        assert "NEXT_PUBLIC_API_AUTH_TOKEN" not in text, f"{fpath} exposes NEXT_PUBLIC_API_AUTH_TOKEN"
        assert "API_AUTH_TOKEN" not in text, f"{fpath} references API_AUTH_TOKEN in client code"

