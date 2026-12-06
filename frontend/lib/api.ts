import { RunDetail } from "./types";

interface AnalyzePayload {
  repo_path: string;
  failing_test: string;
  current_diff: string;
  stack_trace: string;
}

export async function analyzeRun(payload: AnalyzePayload): Promise<{ run_id: string }> {
  const res = await fetch("/api/analyze", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    throw new Error(`Failed to analyze: ${res.status} ${res.statusText}`);
  }

  return res.json();
}

export async function getRun(runId: string): Promise<RunDetail> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}`);

  if (!res.ok) {
    throw new Error(`Failed to fetch run ${runId}: ${res.status} ${res.statusText}`);
  }

  return res.json();
}

export async function approveRun(
  runId: string,
  decision: "approved" | "rejected",
  notes?: string
): Promise<{ status: string }> {
  const res = await fetch(`/api/approve/${encodeURIComponent(runId)}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ decision, notes }),
  });

  if (!res.ok) {
    throw new Error(`Failed to submit approval for run ${runId}: ${res.status} ${res.statusText}`);
  }

  return res.json();
}
