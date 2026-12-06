"""Stub nodes for Phase 10 / UI boundaries.
These allow the Phase 8 LangGraph topology to compile and route correctly.
"""

from app.graph.state import SentinelState


def report_ready_fix_node(state: SentinelState) -> dict:
    """Stub for generating a human-readable report for a ready fix."""
    return {"final_report": "### FIX READY\nA fix has been generated and verified in the sandbox."}


def human_approval_node(state: SentinelState) -> dict:
    """Stub for Phase 11-13 UI boundary (STALE_TEST manual review)."""
    decision = state.get("human_decision")
    if decision == "approved":
        return {"status": "done_stale_test_approved"}
    elif decision == "rejected":
        return {"status": "done_stale_test_rejected"}
    return {"status": "awaiting_human_approval"}


def human_review_node(state: SentinelState) -> dict:
    """Stub for Phase 11-13 UI boundary (UNCERTAIN human review)."""
    return {"status": "done_uncertain_human_review"}


def human_escalation_node(state: SentinelState) -> dict:
    """Stub for Phase 11-13 UI boundary (REGRESSION retries exhausted)."""
    return {"status": "done_regression_escalated"}
