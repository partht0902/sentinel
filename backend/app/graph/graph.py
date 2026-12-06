"""LangGraph StateGraph definition for Sentinel.

This module wires together all the agent nodes into a single state machine,
enforcing the routing logic and structural safety constraints (e.g., the
mandatory human approval gate for test updates).
"""

from langgraph.graph import StateGraph, START, END

from app.graph.state import SentinelState
from app.agents.flakiness_prober import flakiness_prober_node
from app.agents.evidence_gatherer import evidence_gatherer_node
from app.agents.base_commit_prober import base_commit_prober_node
from app.agents.deterministic_rules import deterministic_rules_node
from app.agents.classifier import classifier_node
from app.agents.flaky_reporter import flaky_reporter_node
from app.agents.environment_reporter import environment_reporter_node
from app.agents.test_update_proposer import test_update_proposer_node

# Stub nodes for future UI/execution phases
from app.agents.stubs import (
    human_approval_node,
    human_review_node,
    human_escalation_node,
    report_ready_fix_node,
)
from app.agents.fix_proposer import fix_proposer_node
from app.agents.sandbox_verifier import sandbox_verifier_node


def route_deterministic_rules(state: SentinelState) -> str:
    """Routes based on the deterministic rules output, skipping the classifier if a rule fired."""
    classification = state.get("classification")
    if classification:
        # A rule fired, use the same routing logic as the classifier
        return route_classifier(state)
    # No rule fired, fall through to the LLM
    return "classifier_node"



def route_classifier(state: SentinelState) -> str:
    """Routes based on the classification output of the classifier_node."""
    classification = state.get("classification")
    if classification == "FLAKY":
        return "flaky_reporter_node"
    elif classification == "ENVIRONMENT":
        return "environment_reporter_node"
    elif classification == "STALE_TEST":
        return "test_update_proposer_node"
    elif classification == "REGRESSION":
        return "fix_proposer_node"
    elif classification == "UNCERTAIN":
        return "human_review_node"
    
    # Fallback (should not happen given strict enum, but required by type system)
    return END


def route_sandbox_verifier(state: SentinelState) -> str:
    """Routes based on the verification result from the sandbox."""
    status = state.get("status")
    if status == "done_regression_fixed":
        return "report_ready_fix_node"
    elif status == "done_regression_escalated":
        return "human_escalation_node"
    else:
        # e.g., status == "proposing_fix" (retry loop)
        return "fix_proposer_node"


def create_sentinel_graph(checkpointer=None):
    """Builds and compiles the Sentinel StateGraph."""
    workflow = StateGraph(SentinelState)

    # 1. Add all nodes
    workflow.add_node("flakiness_prober_node", flakiness_prober_node)
    workflow.add_node("evidence_gatherer_node", evidence_gatherer_node)
    workflow.add_node("base_commit_prober_node", base_commit_prober_node)
    workflow.add_node("deterministic_rules_node", deterministic_rules_node)
    workflow.add_node("classifier_node", classifier_node)
    workflow.add_node("flaky_reporter_node", flaky_reporter_node)
    workflow.add_node("environment_reporter_node", environment_reporter_node)
    workflow.add_node("test_update_proposer_node", test_update_proposer_node)
    
    workflow.add_node("fix_proposer_node", fix_proposer_node)
    workflow.add_node("sandbox_verifier_node", sandbox_verifier_node)
    workflow.add_node("report_ready_fix_node", report_ready_fix_node)
    workflow.add_node("human_approval_node", human_approval_node)
    workflow.add_node("human_review_node", human_review_node)
    workflow.add_node("human_escalation_node", human_escalation_node)

    # 2. Add structural edges (linear flows)
    workflow.add_edge(START, "flakiness_prober_node")
    workflow.add_edge("flakiness_prober_node", "evidence_gatherer_node")
    workflow.add_edge("evidence_gatherer_node", "base_commit_prober_node")
    workflow.add_edge("base_commit_prober_node", "deterministic_rules_node")
    
    # Terminal reporters go to END
    workflow.add_edge("flaky_reporter_node", END)
    workflow.add_edge("environment_reporter_node", END)
    
    # Terminal UI boundaries go to END for now
    workflow.add_edge("report_ready_fix_node", END)
    workflow.add_edge("human_review_node", END)
    workflow.add_edge("human_escalation_node", END)

    # HARD CONSTRAINT: Test Update Proposer MUST go to Human Approval Node
    workflow.add_edge("test_update_proposer_node", "human_approval_node")
    workflow.add_edge("human_approval_node", END)
    
    # Fix Proposer always goes to Sandbox Verifier
    workflow.add_edge("fix_proposer_node", "sandbox_verifier_node")

    # 3. Add conditional edges (routers)
    workflow.add_conditional_edges(
        "deterministic_rules_node",
        route_deterministic_rules,
        {
            "classifier_node": "classifier_node",
            "flaky_reporter_node": "flaky_reporter_node",
            "environment_reporter_node": "environment_reporter_node",
            "test_update_proposer_node": "test_update_proposer_node",
            "fix_proposer_node": "fix_proposer_node",
            "human_review_node": "human_review_node",
            END: END,
        }
    )

    workflow.add_conditional_edges(
        "classifier_node",
        route_classifier,
        {
            "flaky_reporter_node": "flaky_reporter_node",
            "environment_reporter_node": "environment_reporter_node",
            "test_update_proposer_node": "test_update_proposer_node",
            "fix_proposer_node": "fix_proposer_node",
            "human_review_node": "human_review_node",
            END: END,
        }
    )

    workflow.add_conditional_edges(
        "sandbox_verifier_node",
        route_sandbox_verifier,
        {
            "report_ready_fix_node": "report_ready_fix_node",
            "fix_proposer_node": "fix_proposer_node",
            "human_escalation_node": "human_escalation_node",
        }
    )

    # Compile the graph
    app = workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_approval_node"]
    )
    return app

# A compiled instance for easy import
graph = create_sentinel_graph()
