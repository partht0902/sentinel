import subprocess
import json
import os
from pathlib import Path
import re

MODELS = [
    "openai/gpt-oss-20b:free",
    "google/gemma-4-26b-a4b-it:free",
    "poolside/laguna-s-2.1:free"
]

def update_env(model_name):
    env_path = Path(".env")
    content = env_path.read_text(encoding="utf-8")
    content = re.sub(r"CLASSIFIER_MODEL=.*", f"CLASSIFIER_MODEL={model_name}", content)
    env_path.write_text(content, encoding="utf-8")
    
def main():
    results = {}
    for model in MODELS:
        print(f"==================================================")
        print(f"Running eval for model: {model}")
        print(f"==================================================")
        update_env(model)
        
        # Clear existing eval_results.json to ensure we don't read a stale one
        res_path = Path("eval_results.json")
        if res_path.exists():
            res_path.unlink()
            
        process = subprocess.run([r".venv\Scripts\python.exe", "-m", "app.eval.run_eval"], check=False)
        
        if res_path.exists():
            data = json.loads(res_path.read_text(encoding="utf-8"))
            results[model] = data
            malformed = data.get("malformed_tool_call_count", 0)
            print(f"Model {model} completed. Malformed count: {malformed}")
        else:
            print(f"Model {model} failed completely (no eval_results.json).")
            results[model] = None
            
    print("\n\n--- SUMMARY ---")
    best_model = None
    min_malformed = float('inf')
    
    for m, d in results.items():
        if d:
            malf = d.get('malformed_tool_call_count', 0)
            acc = d.get('accuracies', {}).get('overall', 0)
            print(f"{m}: Malformed calls = {malf}, Accuracy = {acc}")
            if malf < min_malformed:
                min_malformed = malf
                best_model = m
        else:
            print(f"{m}: FAILED")
            
    if best_model:
        print(f"\nBest model is {best_model} with {min_malformed} malformed calls.")
        update_env(best_model)
    else:
        print("\nAll models failed.")

if __name__ == "__main__":
    main()
