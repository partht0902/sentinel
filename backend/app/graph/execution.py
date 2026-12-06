import logging
from sqlalchemy.orm import Session
from psycopg_pool import ConnectionPool
from langgraph.checkpoint.postgres import PostgresSaver

from app.db.session import SessionLocal
from app.db.models import Run, Classification, Evidence, HumanDecision
from app.graph.graph import create_sentinel_graph
from app.graph.state import SentinelState
from app.config import settings

logger = logging.getLogger(__name__)


def _sanitize_error_message(raw_error: str) -> str:
    """Map internal node/graph errors to safe, non-leaky API messages."""
    lowered = raw_error.lower()
    if "sandbox" in lowered or "docker" in lowered:
        return "SANDBOX_ERROR: Test sandbox execution failed. Check server logs for details."
    if "classification" in lowered or "openrouter" in lowered or "api" in lowered:
        return "CLASSIFIER_ERROR: Failure classification failed. Check server logs for details."
    if "fix proposal" in lowered or "test update proposal" in lowered:
        return "PROPOSER_ERROR: Fix proposal generation failed. Check server logs for details."
    if "path" in lowered or "traversal" in lowered:
        return "PATH_VALIDATION_ERROR: Invalid file path encountered during analysis."
    return "INTERNAL_ERROR: Analysis pipeline failed. Check server logs for details."

def execute_sentinel_run(run_id: str, state_update: dict | None = None) -> None:
    """
    Executes the Sentinel LangGraph for a specific run_id and persists state.
    If state_update is None, it initializes the state from the DB and runs from START.
    If state_update is provided, it resumes execution from the checkpointer.
    """
    db: Session = SessionLocal()
    try:
        run_record = db.query(Run).filter(Run.id == run_id).first()
        if not run_record:
            print(f"Run {run_id} not found.")
            return

        # Setup Postgres checkpointer using psycopg pool
        conninfo = settings.DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://")
        with ConnectionPool(conninfo=conninfo, max_size=10, kwargs={"autocommit": True}) as pool:
            checkpointer = PostgresSaver(pool)
            checkpointer.setup()
            
            graph = create_sentinel_graph(checkpointer=checkpointer)
            config = {"configurable": {"thread_id": run_id}}

            if state_update is None:
                # Initialize State
                state: SentinelState = {
                    "run_id": str(run_record.id),
                    "repo_path": run_record.repo_path,
                    "failing_test": run_record.failing_test,
                    "stack_trace": run_record.stack_trace or "",
                    "current_diff": run_record.current_diff,
                    "rerun_results": [],
                    "git_evidence": None,
                    "classification": None,
                    "classification_confidence": None,
                    "classification_reasoning": None,
                    "classification_evidence_cited": None,
                    "retry_count": run_record.retry_count,
                    "max_retries": settings.MAX_RETRIES,
                    "proposed_fix": run_record.proposed_fix,
                    "fix_verified": run_record.fix_verified,
                    "requires_human_approval": run_record.requires_human_approval,
                    "human_decision": None,
                    "status": "pending",
                    "error": None,
                    "final_report": None
                }
                
                run_record.status = "running"
                db.commit()
                input_state = state
            else:
                input_state = state_update

            # Invoke Graph
            try:
                final_state = graph.invoke(input_state, config=config)
            except Exception:
                run_record.status = "error"
                logger.exception("Graph execution crashed for run_id=%s", run_id)
                run_record.error = "INTERNAL_ERROR: Graph execution failed. Check server logs for details."
                db.commit()
                return

            # Persist Final State
            run_record.status = final_state.get("status") or "completed"
            run_record.stack_trace = final_state.get("stack_trace")
            run_record.proposed_fix = final_state.get("proposed_fix")
            run_record.fix_verified = final_state.get("fix_verified")
            run_record.requires_human_approval = final_state.get("requires_human_approval") or False
            
            if final_state.get("final_report"):
                run_record.final_report = final_state.get("final_report")
            
            if final_state.get("error"):
                run_record.status = "error"
                logger.error("Node error for run_id=%s: %s", run_id, final_state["error"])
                run_record.error = _sanitize_error_message(str(final_state["error"]))
                
            # Persist Evidence
            if final_state.get("rerun_results") or final_state.get("git_evidence"):
                existing_evidence = db.query(Evidence).filter(Evidence.run_id == run_record.id).first()
                if not existing_evidence:
                    evidence = Evidence(
                        run_id=run_record.id,
                        rerun_results=final_state.get("rerun_results", []),
                        git_evidence=final_state.get("git_evidence", {})
                    )
                    db.add(evidence)

            # Persist Classification
            if final_state.get("classification"):
                existing_classification = db.query(Classification).filter(Classification.run_id == run_record.id).first()
                if not existing_classification:
                    classification = Classification(
                        run_id=run_record.id,
                        classification=final_state.get("classification"),
                        confidence=final_state.get("classification_confidence", 0.0),
                        evidence_cited=final_state.get("classification_evidence_cited", []),
                        reasoning=final_state.get("classification_reasoning", "")
                    )
                    db.add(classification)

            db.commit()

    finally:
        db.close()
