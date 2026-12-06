from app.graph.state import SentinelState

def environment_reporter_node(state: SentinelState) -> dict:
    """
    Terminal node for ENVIRONMENT failures.
    Generates a human-readable final report based on the stack trace and classification reasoning.
    """
    report = (
        f"### ENVIRONMENT FAILURE DETECTED\n"
        f"**Test:** {state.get('failing_test')}\n\n"
        f"**Summary:** The failure was caused by an environment issue (e.g., missing dependencies, configuration, or external services), not by the application logic in the current diff.\n\n"
        f"**Reasoning:**\n{state.get('classification_reasoning', 'No reasoning provided.')}\n\n"
        f"**Original Error Context:**\n```\n{state.get('stack_trace', '')[:500]}...\n```\n"
    )
    return {"final_report": report, "status": "done_environment"}
