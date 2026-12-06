"""Manual test for the LangGraph topology.

Injects mocked state bypassing the initial expensive steps, and verifies
that the graph correctly routes through to the terminal nodes.
"""

from app.graph.graph import graph
from app.graph.state import SentinelState


def run_mock_graph(initial_state: SentinelState):
    print(f"\n--- Testing Route for Classification: {initial_state.get('classification')} ---")
    
    # We bypass the start nodes by calling invoke with a specific sub-node or just
    # letting it run from a mocked point. LangGraph by default runs from START.
    # To bypass START, we would need to compile with an entry point, or just mock
    # the classifier_node. Since the real pipeline requires actual tests/repos to run
    # the prober, we will mock the first three nodes by monkeypatching for this test.
    
    import app.agents.flakiness_prober
    import app.agents.evidence_gatherer
    import app.agents.classifier
    
    # Monkeypatch to avoid real work
    app.agents.flakiness_prober.flakiness_prober_node = lambda state: {"status": "gathering_evidence"}
    app.agents.evidence_gatherer.evidence_gatherer_node = lambda state: {"status": "classifying"}
    # The classifier mock needs to return the classification we want to test
    def mock_classifier(state):
        return {
            "classification": state.get("classification"),
            "classification_confidence": 1.0,
            "classification_reasoning": "Mocked",
            "classification_evidence_cited": [],
        }
    app.agents.classifier.classifier_node = mock_classifier
    
    # Recompile graph to pick up monkeypatched functions
    from app.graph.graph import create_sentinel_graph
    test_graph = create_sentinel_graph()
    
    final_state = test_graph.invoke(initial_state)
    print(f"Final Status: {final_state.get('status')}")
    if final_state.get("final_report"):
        print(f"Final Report First Line: {final_state['final_report'].splitlines()[0]}")
    if final_state.get("requires_human_approval"):
        print("Requires Human Approval: True")


def main():
    base_state: SentinelState = {
        "run_id": "test",
        "repo_path": "/mock/repo",
        "failing_test": "test.py::test",
        "stack_trace": "mock",
        "current_diff": "mock",
        "rerun_results": [],
        "git_evidence": None,
        "classification": None,
        "classification_confidence": None,
        "classification_reasoning": None,
        "classification_evidence_cited": None,
        "retry_count": 0,
        "max_retries": 3,
        "proposed_fix": None,
        "fix_verified": None,
        "requires_human_approval": False,
        "human_decision": None,
        "status": "pending",
        "error": None,
        "final_report": None
    }
    
    for cls in ["FLAKY", "ENVIRONMENT", "STALE_TEST", "REGRESSION", "UNCERTAIN"]:
        state = base_state.copy()
        state["classification"] = cls
        run_mock_graph(state)

if __name__ == "__main__":
    main()
