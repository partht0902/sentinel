from app.agents.flaky_reporter import flaky_reporter_node
from app.agents.environment_reporter import environment_reporter_node
from app.graph.state import SentinelState

def main():
    print("Testing flaky_reporter_node...")
    flaky_state: SentinelState = {
        "run_id": "test-run",
        "repo_path": "/repo",
        "failing_test": "tests/test_demo.py::test_flaky",
        "stack_trace": "AssertionError: random() < 0.5",
        "current_diff": "",
        "rerun_results": [
            {"run_number": 1, "passed": False, "duration_seconds": 0.1, "stdout_tail": ""},
            {"run_number": 2, "passed": True, "duration_seconds": 0.1, "stdout_tail": ""},
            {"run_number": 3, "passed": False, "duration_seconds": 0.1, "stdout_tail": ""}
        ],
        "git_evidence": None,
        "classification": "FLAKY",
        "classification_confidence": 1.0,
        "classification_reasoning": "The test passed 1 out of 3 times with no code changes.",
        "classification_evidence_cited": [],
        "retry_count": 0,
        "max_retries": 3,
        "proposed_fix": None,
        "fix_verified": None,
        "requires_human_approval": False,
        "human_decision": None,
        "status": "classifying",
        "error": None,
        "final_report": None
    }
    
    res = flaky_reporter_node(flaky_state)
    print("\n--- FLAKY REPORT ---")
    print(res["final_report"])
    
    print("\nTesting environment_reporter_node...")
    env_state: SentinelState = {
        "run_id": "test-run",
        "repo_path": "/repo",
        "failing_test": "tests/test_demo.py::test_env",
        "stack_trace": "ImportError: No module named 'missing_pkg'\n    import missing_pkg",
        "current_diff": "",
        "rerun_results": [],
        "git_evidence": None,
        "classification": "ENVIRONMENT",
        "classification_confidence": 0.95,
        "classification_reasoning": "The test fails due to a missing package.",
        "classification_evidence_cited": [],
        "retry_count": 0,
        "max_retries": 3,
        "proposed_fix": None,
        "fix_verified": None,
        "requires_human_approval": False,
        "human_decision": None,
        "status": "classifying",
        "error": None,
        "final_report": None
    }
    
    res = environment_reporter_node(env_state)
    print("\n--- ENVIRONMENT REPORT ---")
    print(res["final_report"])

if __name__ == "__main__":
    main()
