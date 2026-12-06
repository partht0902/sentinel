from app.graph.state import SentinelState

def flaky_reporter_node(state: SentinelState) -> dict:
    """
    Terminal node for FLAKY failures.
    Generates a human-readable final report based on rerun results and classification reasoning.
    """
    total_runs = len(state.get("rerun_results", []))
    passed_runs = sum(1 for r in state.get("rerun_results", []) if r["passed"])
    failed_runs = total_runs - passed_runs
    
    report = (
        f"### FLAKY TEST DETECTED\n"
        f"**Test:** {state.get('failing_test')}\n\n"
        f"**Rerun Summary:** Passed {passed_runs}/{total_runs} times in sandbox environments with identical code.\n\n"
        f"**Reasoning:**\n{state.get('classification_reasoning', 'No reasoning provided.')}\n"
    )
    return {"final_report": report, "status": "done_flaky"}
