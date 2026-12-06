import os
import pprint
import subprocess
import time
from pathlib import Path

import requests

url = "http://localhost:8000/analyze"
repo_path = str(
    Path(__file__).resolve().parent / "app" / "eval" / "scenarios" / "regression_wrong_return" / "repo"
)
diff_out = subprocess.check_output(["git", "diff", "HEAD~1", "HEAD"], cwd=repo_path).decode("utf-8")

headers = {}
api_token = os.environ.get("API_AUTH_TOKEN")
if api_token:
    headers["Authorization"] = f"Bearer {api_token}"

payload = {
    "repo_path": repo_path,
    "failing_test": "tests/test_geometry.py::test_rectangle_area",
    "current_diff": diff_out,
    "stack_trace": "AssertionError: assert 18 == 20\n +  where 18 = rectangle_area(4, 5)",
}

print("Sending analyze request...")
r = requests.post(url, json=payload, headers=headers)
print("POST /analyze status:", r.status_code)
if r.status_code == 200:
    run_id = r.json()["run_id"]
    print(f"Run ID: {run_id}")

    for i in range(25):
        time.sleep(10)
        r2 = requests.get(f"http://localhost:8000/runs/{run_id}", headers=headers)
        data = r2.json()
        print(f"Attempt {i}: Status={data.get('status')}")
        if data.get("status") not in ["pending", "analyzing", "classifying", "proposing_fix", "verifying_fix"]:
            pprint.pprint(data)
            break
else:
    print(r.text)
