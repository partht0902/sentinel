import os
import tempfile
import subprocess
import shutil
from typing import Literal

from app.graph.state import SentinelState
from app.sandbox.runner import SandboxRunner, SandboxError

def base_commit_prober_node(state: SentinelState) -> dict:
    """
    Evaluates the failing test at HEAD~1 using an external git worktree.
    Updates the state with base_commit_test_result (PASSED, FAILED, COULD_NOT_RUN).
    Skips if the test is already definitively FLAKY at HEAD.
    """
    repo_path = state["repo_path"]
    failing_test = state["failing_test"]
    rerun_results = state.get("rerun_results", [])

    # 1. Skip if already established as FLAKY
    if rerun_results:
        passes = any(r["passed"] for r in rerun_results)
        fails = any(not r["passed"] for r in rerun_results)
        if passes and fails:
            # We don't need a base commit result for definitively flaky tests.
            return {"base_commit_test_result": None}

    # 2. External Worktree via tempfile
    temp_dir = tempfile.mkdtemp(prefix="sentinel-base-checkout-")
    
    try:
        # Create worktree at HEAD~1
        add_cmd = ["git", "worktree", "add", temp_dir, "HEAD~1"]
        result = subprocess.run(add_cmd, cwd=repo_path, capture_output=True, text=True)
        if result.returncode != 0:
            return {"base_commit_test_result": "COULD_NOT_RUN"}
        
        # 3. Execution
        runner = SandboxRunner()
        try:
            rerun_result = runner.run_once(repo_path=temp_dir, failing_test=failing_test, run_number=1)
        except SandboxError:
            return {"base_commit_test_result": "COULD_NOT_RUN"}

        # 4. Analyze Results
        if rerun_result["passed"]:
            return {"base_commit_test_result": "PASSED"}
        else:
            stdout = rerun_result["stdout_tail"]
            # Check COULD_NOT_RUN definitions:
            # - Timeout
            if "[sandbox] Test run exceeded timeout" in stdout:
                return {"base_commit_test_result": "COULD_NOT_RUN"}
            
            # - Collection error naming that specific test / not found at HEAD~1
            if "ERROR: file or directory not found:" in stdout or "ERROR: not found:" in stdout:
                return {"base_commit_test_result": "COULD_NOT_RUN"}
                
            return {"base_commit_test_result": "FAILED"}

    finally:
        # Guaranteed Cleanup
        remove_cmd = ["git", "worktree", "remove", temp_dir, "--force"]
        subprocess.run(remove_cmd, cwd=repo_path, capture_output=True, text=True)
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
