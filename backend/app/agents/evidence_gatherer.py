"""Evidence-gathering node: pulls git history for the failing test file and any
source files touched by the current diff."""

from app.config import settings
from app.git.evidence import gather_evidence
from app.graph.state import SentinelState


def evidence_gatherer_node(state: SentinelState) -> dict:
    """Reads state['repo_path'], state['failing_test'], state['current_diff'] and
    calls gather_evidence(...) using settings.GIT_EVIDENCE_COMMIT_LIMIT.

    On success: {"git_evidence": GitEvidence, "status": "classifying"}
    On any exception: {"error": "<description>"}  — no "status" key, so LangGraph
    does not advance the state's status when this node fails.

    Never raises — all exceptions are caught and turned into the error update above.
    """
    try:
        git_evidence = gather_evidence(
            repo_path=state["repo_path"],
            failing_test=state["failing_test"],
            current_diff=state["current_diff"],
            commit_limit=settings.GIT_EVIDENCE_COMMIT_LIMIT,
        )
    except Exception as e:  # defensive: a node must never raise out into the graph
        return {"error": f"Evidence gathering failed: {e}"}

    return {"git_evidence": git_evidence, "status": "classifying"}