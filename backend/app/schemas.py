from pydantic import BaseModel, Field
from typing import Optional, Literal

class AnalyzeRequest(BaseModel):
    repo_path: str = Field(..., description="Absolute path to the repository")
    failing_test: str = Field(..., description="Pytest node ID of the failing test (e.g., tests/test_foo.py::test_bar)")
    current_diff: str = Field(..., description="Unified diff string of the failure context")
    stack_trace: str = Field(..., description="Stack trace or CI log of the failing test")


class AnalyzeResponse(BaseModel):
    run_id: str


class ApproveRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: Optional[str] = None


class ApproveResponse(BaseModel):
    status: str
