"""Sandbox Verifier node for Sentinel.

Takes the proposed code fix, applies it in-memory, writes to a temporary location,
and runs the Sandbox to verify if the regression is fixed without modifying the host repo.
"""
import os
import tempfile
from pathlib import Path
from typing import Any

from app.config import settings
from app.graph.state import SentinelState
from app.sandbox.runner import SandboxRunner, SandboxError
from app.security import PathValidationError, resolve_safe_path


def sandbox_verifier_node(state: SentinelState) -> dict:
    proposed_fix = state.get("proposed_fix")
    if not proposed_fix or not isinstance(proposed_fix, dict):
        return {"error": "No valid proposed_fix found in state."}

    modifications = proposed_fix.get("modifications", [])
    repo_path = state["repo_path"]
    failing_test = state["failing_test"]
    retry_count = state.get("retry_count", 0)

    # Use a temporary directory to store the patched files
    with tempfile.TemporaryDirectory() as temp_dir:
        file_mounts = {}
        
        try:
            # Apply modifications
            for mod in modifications:
                file_path = mod.get("file_path")
                search_string = mod.get("search_string")
                replace_string = mod.get("replace_string")
                
                if not file_path or not search_string or replace_string is None:
                    continue

                # Validate LLM-generated file_path against both repo_path and temp_dir
                abs_host_path = resolve_safe_path(repo_path, file_path)
                with open(abs_host_path, "r", encoding="utf-8") as f:
                    content = f.read()

                # Apply patch
                # We use strict string replacement
                if search_string not in content:
                    raise RuntimeError(f"Search string not found in {file_path}. The proposed fix could not be applied.")
                
                new_content = content.replace(search_string, replace_string)

                # Write to temp file confined strictly inside temp_dir
                temp_file_path = resolve_safe_path(temp_dir, file_path)
                temp_file_path.parent.mkdir(parents=True, exist_ok=True)
                with open(temp_file_path, "w", encoding="utf-8") as f:
                    f.write(new_content)

                # Mount in container over the original file
                rel_posix = Path(file_path.replace("\\", "/")).as_posix().lstrip("/")
                container_path = f"/repo/{rel_posix}"
                file_mounts[str(temp_file_path)] = container_path

            # Run Sandbox
            runner = SandboxRunner()
            # Use run_number = retry_count + 1
            result = runner.run_once(repo_path, failing_test, retry_count + 1, file_mounts=file_mounts)
            
        except Exception as e:
            # Sandbox or patching error
            result = {
                "passed": False,
                "stdout_tail": f"Verifier encountered an error: {e}",
                "run_number": retry_count + 1,
                "duration_seconds": 0.0
            }
        
    # Check results
    if getattr(result, "passed", result.get("passed") if isinstance(result, dict) else False):
        return {
            "status": "done_regression_fixed",
            "fix_verified": True
        }
    else:
        # Failed to fix
        rerun_results = state.get("rerun_results", [])
        new_result_dict = result if isinstance(result, dict) else {
            "run_number": result.run_number,
            "passed": result.passed,
            "duration_seconds": result.duration_seconds,
            "stdout_tail": result.stdout_tail
        }
        rerun_results.append(new_result_dict)
        
        new_retry_count = retry_count + 1
        if new_retry_count >= settings.MAX_RETRIES:
            return {
                "status": "done_regression_escalated",
                "retry_count": new_retry_count,
                "rerun_results": rerun_results
            }
        else:
            return {
                "status": "proposing_fix",
                "retry_count": new_retry_count,
                "rerun_results": rerun_results
            }
