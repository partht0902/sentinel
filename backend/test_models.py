import os
import sys
import json
import time
from pathlib import Path
import re

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.agents.classifier import classify_failure

MODELS = [
    "openai/gpt-oss-20b:free",
    "google/gemma-4-26b-a4b-it:free",
    "qwen/qwen3-next-80b-a3b-instruct:free"
]

def update_env(model_name):
    env_path = Path(".env")
    content = env_path.read_text(encoding="utf-8")
    content = re.sub(r"CLASSIFIER_MODEL=.*", f"CLASSIFIER_MODEL={model_name}", content)
    env_path.write_text(content, encoding="utf-8")
    os.environ["CLASSIFIER_MODEL"] = model_name
    from app.config import settings
    settings.CLASSIFIER_MODEL = model_name

def main():
    os.environ["SENTINEL_NO_CACHE"] = "1"
    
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
    
    working_model = None
    
    for model in MODELS:
        print(f"\n--- Testing model: {model} ---")
        update_env(model)
        
        try:
            result = classify_failure(dummy_state)
            actual_model = result.get('actual_model_used')
            print(f"SUCCESS! Tool call parsed correctly.")
            print(f"actual_model_used matches expected? {actual_model == model} (Got: {actual_model})")
            
            if actual_model == model:
                working_model = model
                break
        except Exception as e:
            print(f"FAILED: {e}")
            
    if working_model:
        print(f"\nWorking model found: {working_model}")
        print("Testing cache hit with working model...")
        del os.environ["SENTINEL_NO_CACHE"]
        t0 = time.time()
        res1 = classify_failure(dummy_state)
        t1 = time.time()
        print(f"Run 1 (API) took {t1-t0:.2f}s")
        
        t2 = time.time()
        res2 = classify_failure(dummy_state)
        t3 = time.time()
        print(f"Run 2 (Cache) took {t3-t2:.2f}s")
    else:
        print("\nALL MODELS FAILED.")

if __name__ == "__main__":
    main()
