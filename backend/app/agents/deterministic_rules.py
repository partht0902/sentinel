import re
import os
from typing import Optional
from app.graph.state import SentinelState

def apply_deterministic_rules(state: SentinelState) -> Optional[dict]:
    """
    Applies deterministic heuristics to pre-classify failures.
    Returns a dict matching the classification output schema if a rule fires,
    otherwise returns None to fall through to the LLM.
    """
    
    # 1. FLAKY Rule
    rerun_results = state.get("rerun_results", [])
    if rerun_results:
        passes = any(r["passed"] for r in rerun_results)
        fails = any(not r["passed"] for r in rerun_results)
        if passes and fails:
            return {
                "classification": "FLAKY",
                "confidence": 1.0,
                "evidence_cited": ["rerun_results contain both a pass and a fail"],
                "reasoning": "The test failed initially but passed upon rerun without any code changes, confirming it is non-deterministic (flaky).",
                "actual_model_used": "deterministic_rule"
            }

    # 2. ENVIRONMENT Rule
    if not rerun_results:
        return None
        
    stdout_tail = rerun_results[0].get("stdout_tail", "")
    git_evidence = state.get("git_evidence", {})
    
    # Construct the set of all files touched by the diff
    changed_files = set()
    if git_evidence.get("diff_touches_test_file") and git_evidence.get("test_file_path"):
        changed_files.add(git_evidence["test_file_path"])
    for src in git_evidence.get("source_files", []):
        changed_files.add(src)

    # Patterns to match known environment exceptions
    patterns = [
        (r"ModuleNotFoundError: No module named '(.+?)'", "module"),
        (r"ImportError: cannot import name '.*' from '(.+?)'", "module"),
        (r"FileNotFoundError: .* No such file or directory: '(.+?)'", "file"),
    ]
    
    env_target = None
    target_type = None
    
    for pattern, t_type in patterns:
        match = re.search(pattern, stdout_tail)
        if match:
            env_target = match.group(1)
            if t_type == "file":
                env_target = os.path.basename(env_target)
            target_type = t_type
            break
            
    # Check for KeyError on os.environ
    if not env_target and "KeyError:" in stdout_tail and "os.environ" in stdout_tail:
        match = re.search(r"KeyError: '(.+?)'", stdout_tail)
        if match:
            env_target = match.group(1)
            target_type = "env_var"

    if env_target:
        # Extract the file where the exception originated
        traceback_files = set()
        for tb_match in re.finditer(r"^([a-zA-Z0-9_\-\.\/]+):\d+: in", stdout_tail, re.MULTILINE):
            tb_file = tb_match.group(1)
            # Remove /repo/ prefix if present
            if tb_file.startswith("/repo/"):
                tb_file = tb_file[6:]
            traceback_files.add(tb_file)
            
        # Check if any changed file relates to the target or originated the exception
        related = False
        for c_file in changed_files:
            if c_file in traceback_files:
                related = True
                break
            # If target string is a substring of the changed file (e.g., config.json inside app/config.json)
            if target_type in ["module", "file"] and env_target in c_file:
                related = True
                break
                
        if not related:
            return {
                "classification": "ENVIRONMENT",
                "confidence": 1.0,
                "evidence_cited": [f"stdout shows {target_type} error for '{env_target}'", "diff does not touch related files"],
                "reasoning": f"The test failed due to a missing {target_type} ({env_target}), but the current diff does not touch any files related to this failure. This indicates a broken environment rather than a code regression.",
                "actual_model_used": "deterministic_rule"
            }

    return None

def deterministic_rules_node(state: SentinelState) -> dict:
    res = apply_deterministic_rules(state)
    if res:
        return {
            "classification": res["classification"],
            "classification_confidence": res["confidence"],
            "classification_reasoning": res["reasoning"],
            "classification_evidence_cited": res["evidence_cited"],
        }
    return {}
