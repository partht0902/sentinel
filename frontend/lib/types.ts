export interface GitCommitSummary {
  sha: string;
  author: string;
  date: string;
  message: string;
}

export interface GitSourceFileEvidence {
  path: string;
  history?: GitCommitSummary[];
}

export interface GitEvidenceSummary {
  diff_touches_test_file?: boolean;
  diff_touches_source_files?: boolean;
  test_file_path?: string;
  test_file_history?: GitCommitSummary[];
  source_files?: GitSourceFileEvidence[];
}

export interface RunDetail {
  run_id: string;
  status: string;
  repo_path: string;
  failing_test: string;
  current_diff: string;
  stack_trace: string;
  classification: string | null;
  classification_confidence: number | null;
  classification_reasoning: string | null;
  classification_evidence_cited: string[] | null;
  rerun_results: Array<{
    run_number: number;
    passed: boolean;
    duration_seconds: number;
    stdout_tail: string;
  }>;
  git_evidence: GitEvidenceSummary | null;
  proposed_fix: {
    diff: string;
    explanation: string;
    requires_test_change: boolean;
  } | null;
  final_report: string | null;
  requires_human_approval: boolean;
  human_decision: "approved" | "rejected" | null;
  error: string | null;
}
