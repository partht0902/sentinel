import os
import sys
import json
from pathlib import Path
import re

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from app.agents.classifier import classify_failure

MODELS = [
    "openai/gpt-oss-20b:free",
    "google/gemma-4-26b-a4b-it:free",
    "qwen/qwen3-next-80b-a3b-instruct:free",
    "openai/gpt-oss-120b:free",
    "poolside/laguna-s-2.1:free"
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
            print(f"PASS (actual_model_used: {actual_model})")
        except Exception as e:
            # Print exact failure
            print(f"FAIL: {type(e).__name__} - {str(e)}")

if __name__ == "__main__":
    main()
