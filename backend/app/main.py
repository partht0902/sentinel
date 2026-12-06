import uuid
from fastapi import FastAPI, BackgroundTasks, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db
from app.db.models import Run, HumanDecision, Classification, Evidence
from app.schemas import AnalyzeRequest, AnalyzeResponse, ApproveRequest, ApproveResponse
from app.graph.execution import execute_sentinel_run
from app.security import PathValidationError, resolve_safe_path, validate_repo_path, verify_api_token

app = FastAPI(title="Sentinel")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/analyze", response_model=AnalyzeResponse, dependencies=[Depends(verify_api_token)])
def analyze(
    request: AnalyzeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Kicks off a Sentinel analysis run."""
    try:
        validated_repo = validate_repo_path(request.repo_path, settings.ALLOWED_REPOS_ROOT)
        test_file = request.failing_test.split("::")[0]
        resolve_safe_path(validated_repo, test_file)
    except PathValidationError:
        raise HTTPException(status_code=400, detail="Invalid repository or test file path")

    run = Run(
        repo_path=str(validated_repo),
        failing_test=request.failing_test,
        current_diff=request.current_diff,
        stack_trace=request.stack_trace,
        status="pending",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Note: BackgroundTasks runs in the same process/event loop.
    # For a production system with long-running Docker+LLM tasks,
    # a real task queue (like Celery or arq) is required.
    background_tasks.add_task(execute_sentinel_run, str(run.id))
    return AnalyzeResponse(run_id=str(run.id))


@app.get("/runs/{run_id}", dependencies=[Depends(verify_api_token)])
def get_run(run_id: str, db: Session = Depends(get_db)):
    """Fetches the status and results of a Sentinel run."""
    try:
        run_uuid = uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run_id format")

    run = db.query(Run).filter(Run.id == run_uuid).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    classification = db.query(Classification).filter(Classification.run_id == run_uuid).first()
    evidence = db.query(Evidence).filter(Evidence.run_id == run_uuid).first()

    return {
        "id": str(run.id),
        "status": run.status,
        "repo_path": run.repo_path,
        "failing_test": run.failing_test,
        "current_diff": run.current_diff,
        "stack_trace": run.stack_trace,
        "classification": classification.classification if classification else None,
        "classification_confidence": classification.confidence if classification else None,
        "classification_reasoning": classification.reasoning if classification else None,
        "classification_evidence_cited": classification.evidence_cited if classification else None,
        "rerun_results": evidence.rerun_results if evidence else [],
        "git_evidence": evidence.git_evidence if evidence else None,
        "proposed_fix": run.proposed_fix,
        "requires_human_approval": run.requires_human_approval,
        "human_decision": run.human_decision,
        "error": run.error,
        "final_report": run.final_report,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
    }


@app.post("/approve/{run_id}", response_model=ApproveResponse, dependencies=[Depends(verify_api_token)])
def approve_run(
    run_id: str,
    request: ApproveRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Endpoint for human-in-the-loop approvals."""
    try:
        run_uuid = uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run_id format")

    run = db.query(Run).filter(Run.id == run_uuid).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if run.status != "awaiting_human_approval":
        raise HTTPException(status_code=400, detail="Run is not awaiting approval")

    # Record the decision
    decision_record = HumanDecision(
        run_id=run.id,
        decision=request.decision,
        decision_context="Approval for proposed test update",
        notes=request.notes,
    )
    db.add(decision_record)

    run.human_decision = request.decision
    if request.decision == "approved":
        run.status = "done_stale_test_approved"
    else:
        run.status = "done_stale_test_rejected"

    db.commit()

    # Resume graph execution with the new decision injected into the state
    background_tasks.add_task(execute_sentinel_run, str(run.id), {"human_decision": request.decision})

    return ApproveResponse(status=run.status)
