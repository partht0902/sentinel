import os, sys, json
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from app.agents.classifier import classify_failure
from app.config import settings

print(f"Current model in settings: {settings.CLASSIFIER_MODEL}")

dummy_state = {
    "failing_test": "tests/test_dummy.py::test_fake",
    "rerun_results": [{"run_number": 1, "passed": True, "duration_seconds": 0.1, "stdout_tail": ""}],
    "stack_trace": "AssertionError: expected True but got False",
    "base_commit_test_result": "PASSED",
    "current_diff": "diff --git a/app/dummy.py b/app/dummy.py\n--- a/app/dummy.py\n+++ b/app/dummy.py\n@@ -1,2 +1,2 @@\n-def foo(): return True\n+def foo(): return False",
    "git_evidence": {
        "test_file_path": "tests/test_dummy.py",
        "diff_touches_test_file": False,
        "diff_touches_source_files": True,
        "test_file_recent_commits": [],
        "source_files": ["app/dummy.py"],
        "source_file_recent_commits": {}
    }
}

os.environ["SENTINEL_NO_CACHE"] = "1"
try:
    result = classify_failure(dummy_state)
    print("SUCCESS!")
    print(f"actual_model_used: {result.get('actual_model_used')}")
except Exception as e:
    print(f"FAILED: {e}")
