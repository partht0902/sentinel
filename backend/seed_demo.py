import json
import urllib.request
import urllib.parse
from pathlib import Path
import time

def main():
    payload = {
        "repo_path": "/sentinel/demo/repo",
        "failing_test": "test_reporting.py::test_compute_average",
        "current_diff": "--- a/reporting.py\n+++ b/reporting.py\n@@ -10,3 +10,3 @@\n def compute_average(scores):\n-    return round(sum(scores) / len(scores), 2)\n+    # Updated per new reporting spec to use 1 decimal place\n+    return round(sum(scores) / len(scores), 1)\n",
        "stack_trace": "E       AssertionError: assert 85.5 == 85.53\nE       Expected 85.53 but got 85.5\n\ntests/test_reporting.py:15: AssertionError"
    }
    
    req = urllib.request.Request(
        "http://localhost:8000/analyze",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode())
            run_id = result["run_id"]
            
            print(f"✅ Successfully ingested a STALE_TEST failure into Sentinel!")
            print(f"\nSentinel is now analyzing the failure in the background...")
            print(f"\n👉 Wait about 10-15 seconds for the AI to classify it and draft a fix, then open this URL in your browser:")
            print(f"http://localhost:3000/approve/{run_id}")
            
    except Exception as e:
        print(f"Failed to trigger analysis: {e}")

if __name__ == "__main__":
    main()
