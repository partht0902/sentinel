"""Flakiness-probing node: reruns the failing test in isolation, no code changes,
to gather signal on whether the failure is consistent or flaky."""

from app.config import settings
from app.graph.state import SentinelState
from app.sandbox.runner import SandboxError, SandboxRunner


def flakiness_prober_node(state: SentinelState) -> dict:
    """Reruns state['failing_test'] against state['repo_path'] settings.FLAKINESS_RERUNS
    times via SandboxRunner. Returns a partial state update (never the full state).

    On success: {"rerun_results": [...], "status": "gathering_evidence"}
    On any sandbox/docker failure: {"status": "pending", "error": "<description>"}

    Never raises — all exceptions are caught and turned into the error update above.
    """
    repo_path = state["repo_path"]
    failing_test = state["failing_test"]

    try:
        runner = SandboxRunner()
        rerun_results = runner.run_n_times(repo_path, failing_test, settings.FLAKINESS_RERUNS)
    except SandboxError as e:
        return {"status": "pending", "error": str(e)}
    except Exception as e:  # defensive: a node must never raise out into the graph
        return {"status": "pending", "error": f"Unexpected error during flakiness probe: {e}"}

    return {"rerun_results": rerun_results, "status": "gathering_evidence"}
