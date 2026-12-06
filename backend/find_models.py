import os
import sys
import json
import time
from pathlib import Path
import re
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.agents.classifier import classify_failure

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
    
    print("Fetching models from OpenRouter...")
    req = urllib.request.Request("https://openrouter.ai/api/v1/models")
    with urllib.request.urlopen(req) as response:
        models_data = json.loads(response.read().decode())
        
    free_models = [m['id'] for m in models_data['data'] if m['id'].endswith(':free') or m['pricing']['prompt'] == "0"]
    # Sort them to prioritize good ones
    priorities = ["meta-llama", "google/gemma", "mistral", "qwen"]
    def get_priority(m):
        for i, p in enumerate(priorities):
            if p in m: return i
        return 99
        
    free_models.sort(key=get_priority)
    print(f"Found {len(free_models)} free models. Testing the top 10...")
    
    dummy_state = {
        "failing_test": "tests/test_dummy.py::test_fake",
        "rerun_results": [{"run_number": 1, "passed": True, "duration_seconds": 0.1, "stdout_tail": ""}],
        "stack_trace": "AssertionError: expected True but got False",
        "base_commit_test_result": "PASSED",
        "current_diff": "diff --git a/app/dummy.py",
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
    for model in free_models[:10]:
        print(f"\n--- Testing model: {model} ---")
        update_env(model)
        try:
            result = classify_failure(dummy_state)
            actual_model = result.get('actual_model_used')
            print(f"SUCCESS! Tool call parsed correctly.")
            print(f"actual_model_used: {actual_model}")
            working_model = model
            break
        except Exception as e:
            print(f"FAILED: {type(e).__name__} - {e}")
            
    if working_model:
        print(f"\nFOUND WORKING MODEL: {working_model}")
    else:
        print("\nNO WORKING MODELS FOUND IN TOP 10.")

if __name__ == "__main__":
    main()
