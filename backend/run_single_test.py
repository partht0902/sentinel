import os
import sys
import json
import time
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.agents.classifier import classify_failure

def main():
    dummy_state = {
        "failing_test": "tests/test_dummy.py::test_fake",
        "rerun_results": [
            {"run_number": 1, "passed": True, "duration_seconds": 0.1, "stdout_tail": ""},
            {"run_number": 2, "passed": False, "duration_seconds": 0.1, "stdout_tail": "AssertionError"}
        ],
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
    
    print("Calling classify_failure (Run 1 - should hit API)...")
    try:
        t0 = time.time()
        result1 = classify_failure(dummy_state)
        t1 = time.time()
        print(f"Run 1 completed in {t1 - t0:.2f}s. Model used: {result1.get('actual_model_used')}")
        print("Success! Result keys:", list(result1.keys()))
        
        print("\nCalling classify_failure (Run 2 - should hit Cache)...")
        t2 = time.time()
        result2 = classify_failure(dummy_state)
        t3 = time.time()
        print(f"Run 2 completed in {t3 - t2:.2f}s. Model used: {result2.get('actual_model_used')}")
        
    except Exception as e:
        print(f"Error calling classifier: {e}")

if __name__ == "__main__":
    main()
