from typing import TypedDict, Literal, Optional


class RerunResult(TypedDict):
    run_number: int
    passed: bool
    duration_seconds: float
    stdout_tail: str


class GitCommitInfo(TypedDict):
    sha: str
    author: str
    date: str
    message: str
    files_changed: list[str]


class GitEvidence(TypedDict):
    test_file_path: str
    test_file_recent_commits: list[GitCommitInfo]
    source_files: list[str]
    source_file_recent_commits: dict[str, list[GitCommitInfo]]
    current_diff: str
    diff_touches_test_file: bool
    diff_touches_source_files: bool


Classification = Literal["FLAKY", "REGRESSION", "STALE_TEST", "ENVIRONMENT", "UNCERTAIN"]


class ProposedFix(TypedDict):
    diff: str
    explanation: str
    requires_test_change: bool


Status = Literal[
    "pending", "probing_flakiness", "gathering_evidence", "classifying",
    "proposing_fix", "verifying_fix", "awaiting_human_approval",
    "done_flaky", "done_environment", "done_regression_fixed",
    "done_regression_escalated", "done_stale_test_approved",
    "done_stale_test_rejected", "done_uncertain_human_review"
]


class SentinelState(TypedDict):
    run_id: str
    repo_path: str
    failing_test: str
    stack_trace: str
    current_diff: str
    rerun_results: list[RerunResult]
    base_commit_test_result: Optional[Literal["PASSED", "FAILED", "COULD_NOT_RUN"]]
    git_evidence: Optional[GitEvidence]
    classification: Optional[Classification]
    classification_confidence: Optional[float]
    classification_reasoning: Optional[str]
    classification_evidence_cited: Optional[list[str]]
    retry_count: int
    max_retries: int
    proposed_fix: Optional[ProposedFix]
    fix_verified: Optional[bool]
    requires_human_approval: bool
    human_decision: Optional[Literal["approved", "rejected"]]
    status: Status
    error: Optional[str]
    final_report: Optional[str]