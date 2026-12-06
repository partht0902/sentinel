import pytest
from app.agents.deterministic_rules import apply_deterministic_rules
from app.graph.state import SentinelState

def test_flaky_rule_fires():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, "stdout_tail": ""},
            {"passed": True, "run_number": 2, "duration_seconds": 1.0, "stdout_tail": ""},
        ]
    )
    result = apply_deterministic_rules(state)
    assert result is not None
    assert result["classification"] == "FLAKY"
    assert result["confidence"] == 1.0

def test_flaky_rule_bypassed():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, "stdout_tail": "Error"}
        ]
    )
    result = apply_deterministic_rules(state)
    assert result is None

def test_env_module_not_found_unrelated():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, 
             "stdout_tail": "/repo/tests/test_foo.py:10: in foo\nModuleNotFoundError: No module named 'missing_lib'"}
        ],
        git_evidence={
            "test_file_path": "tests/test_foo.py",
            "source_files": ["app/main.py"]
        }
    )
    result = apply_deterministic_rules(state)
    assert result is not None
    assert result["classification"] == "ENVIRONMENT"
    assert "missing_lib" in result["reasoning"]

def test_env_module_not_found_related_by_name():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, 
             "stdout_tail": "/repo/tests/test_foo.py:10: in foo\nModuleNotFoundError: No module named 'missing_lib'"}
        ],
        git_evidence={
            "test_file_path": "tests/test_foo.py",
            "source_files": ["app/missing_lib.py"]  # 'missing_lib' is in this path
        }
    )
    result = apply_deterministic_rules(state)
    assert result is None  # Should fall through to LLM

def test_env_file_not_found_unrelated():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, 
             "stdout_tail": "/repo/app/loader.py:3: in load\nFileNotFoundError: [Errno 2] No such file or directory: '/etc/config.json'"}
        ],
        git_evidence={
            "test_file_path": "tests/test_loader.py",
            "source_files": ["app/main.py"]
        }
    )
    result = apply_deterministic_rules(state)
    assert result is not None
    assert result["classification"] == "ENVIRONMENT"

def test_env_file_not_found_related_by_origin():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, 
             "stdout_tail": "/repo/app/loader.py:3: in load\nFileNotFoundError: [Errno 2] No such file or directory: '/etc/config.json'"}
        ],
        git_evidence={
            "test_file_path": "tests/test_loader.py",
            "source_files": ["app/loader.py"]  # origin file is in diff!
        }
    )
    result = apply_deterministic_rules(state)
    assert result is None

def test_env_key_error_os_environ_unrelated():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, 
             "stdout_tail": "config.py:6: in get_env\nreturn os.environ[\"MY_VAR\"]\nKeyError: 'MY_VAR'"}
        ],
        git_evidence={
            "test_file_path": "tests/test_config.py",
            "source_files": ["app/main.py"]
        }
    )
    result = apply_deterministic_rules(state)
    assert result is not None
    assert result["classification"] == "ENVIRONMENT"
    assert "MY_VAR" in result["reasoning"]

def test_env_key_error_os_environ_related():
    state = SentinelState(
        rerun_results=[
            {"passed": False, "run_number": 1, "duration_seconds": 1.0, 
             "stdout_tail": "config.py:6: in get_env\nreturn os.environ[\"MY_VAR\"]\nKeyError: 'MY_VAR'"}
        ],
        git_evidence={
            "test_file_path": "tests/test_config.py",
            "source_files": ["config.py"]  # Origin is in diff
        }
    )
    result = apply_deterministic_rules(state)
    assert result is None
