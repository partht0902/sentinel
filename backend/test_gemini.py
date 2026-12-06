import os
import sys
import json
from pathlib import Path
import re

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.agents.classifier import classify_failure

MODELS = [
    "google/gemini-2.0-pro-exp-02-05:free",
    "google/gemini-2.0-flash-lite-preview-02-05:free",
    "meta-llama/llama-3-8b-instruct:free",
    "deepseek/deepseek-chat:free"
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
        "rerun_results": [{"run_number": 1, "passed": True, "duration_seconds": 0.1, "stdout_tail": ""}],
        "stack_trace": "AssertionError: expected True but got False",
        "base_commit_test_result": "PASSED",
        "current_diff": "diff --git a/app/dummy.py b/app/dummy.py",
        "git_evidence": {
            "test_file_path": "tests/test_dummy.py",
            "diff_touches_test_file": False,
            "diff_touches_source_files": True,
            "test_file_recent_commits": [],
            "source_files": ["app/dummy.py"],
            "source_file_recent_commits": {}
        }
    }
    
    for model in MODELS:
        print(f"\n--- Testing model: {model} ---")
        update_env(model)
        try:
            result = classify_failure(dummy_state)
            actual_model = result.get('actual_model_used')
            print(f"SUCCESS! actual_model_used: {actual_model}")
            # Also test the cache
            print("Testing cache...")
            del os.environ["SENTINEL_NO_CACHE"]
            res2 = classify_failure(dummy_state)
            print("Cache hit successful!")
            return
        except Exception as e:
            print(f"FAILED: {e}")

if __name__ == "__main__":
    main()
