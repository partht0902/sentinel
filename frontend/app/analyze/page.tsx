"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { analyzeRun, getRun } from "../../lib/api";
import { RunDetail } from "../../lib/types";

export default function AnalyzePage() {
  const [repoPath, setRepoPath] = useState("");
  const [failingTest, setFailingTest] = useState("");
  const [currentDiff, setCurrentDiff] = useState("");
  const [stackTrace, setStackTrace] = useState("");
  
  const [runId, setRunId] = useState<string | null>(null);
  const [runData, setRunData] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async () => {
    setError(null);
    setIsSubmitting(true);
    
    try {
      const data = await analyzeRun({
        repo_path: repoPath,
        failing_test: failingTest,
        current_diff: currentDiff,
        stack_trace: stackTrace,
      });

      setRunId(data.run_id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "An unknown error occurred.");
    } finally {
      setIsSubmitting(false);
    }
  };

  useEffect(() => {
    if (!runId) return;

    const pollStatus = async () => {
      try {
        const data = await getRun(runId);
        setRunData(data);

        if (data.status.startsWith("done_") || data.status === "error") {
          clearInterval(intervalId);
        }
      } catch (err: unknown) {
        console.error("Polling error:", err);
      }
    };

    // Initial poll
    pollStatus();

    // Setup interval
    const intervalId = setInterval(pollStatus, 2000);

    return () => clearInterval(intervalId);
  }, [runId]);

  if (runId) {
    return (
      <div className="min-h-screen bg-slate-50 p-8 font-[family-name:var(--font-geist-sans)] text-slate-900">
        <div className="max-w-3xl mx-auto space-y-8 pt-12">
          <div>
            <h1 className="text-3xl font-bold mb-2">Analysis Run</h1>
            <p className="text-sm text-slate-500 font-mono">{runId}</p>
          </div>

          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200">
            <h2 className="text-lg font-semibold mb-4">Status</h2>
            
            {runData ? (
              <div className="flex items-center space-x-3">
                {!runData.status.startsWith("done_") && runData.status !== "awaiting_human_approval" && runData.status !== "error" && (
                  <div className="animate-spin h-5 w-5 border-2 border-slate-900 border-t-transparent rounded-full" />
                )}
                <span className={`text-lg font-medium px-4 py-2 rounded-md ${runData.status === "error" ? "bg-red-100 text-red-700" : "bg-slate-100"}`}>
                  {runData.status}
                </span>
              </div>
            ) : (
              <p className="text-slate-500">Loading initial status...</p>
            )}

            {runData?.status === "awaiting_human_approval" && (
              <div className="mt-6 p-4 bg-amber-50 border border-amber-200 rounded-lg text-amber-900">
                <p className="font-medium mb-2">Human Approval Required</p>
                <p className="text-sm mb-4">This run needs your review before proceeding.</p>
                <Link href={`/approve/${runId}`} className="inline-block bg-amber-600 text-white px-4 py-2 rounded font-medium text-sm hover:bg-amber-700 transition-colors">
                  Review & Approve
                </Link>
              </div>
            )}

            {runData?.status?.startsWith("done_") && (
              <div className="mt-6 pt-6 border-t border-slate-100">
                <p className="text-green-600 font-medium mb-4">Analysis complete!</p>
                <Link href={`/runs/${runId}`} className="inline-block bg-slate-900 text-white px-6 py-2 rounded-md font-medium hover:bg-slate-800 transition-colors">
                  View Full Report
                </Link>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 p-8 sm:p-12 font-[family-name:var(--font-geist-sans)] text-slate-900">
      <div className="max-w-2xl mx-auto space-y-8 pt-8">
        <div>
          <h1 className="text-3xl font-bold mb-2">New Analysis</h1>
          <p className="text-slate-600">Enter the failure details to start an automated investigation.</p>
        </div>

        {error && (
          <div className="p-4 bg-red-50 text-red-700 border border-red-200 rounded-lg text-sm">
            {error}
          </div>
        )}

        <div className="space-y-5 bg-white p-6 sm:p-8 rounded-xl shadow-sm border border-slate-200">
          <div>
            <label className="block text-sm font-semibold mb-1">Repository Path</label>
            <input 
              type="text" 
              value={repoPath}
              onChange={(e) => setRepoPath(e.target.value)}
              placeholder="/path/to/repo"
              className="w-full border border-slate-300 rounded-md p-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900 focus:border-transparent"
            />
          </div>

          <div>
            <label className="block text-sm font-semibold mb-1">Failing Test</label>
            <input 
              type="text" 
              value={failingTest}
              onChange={(e) => setFailingTest(e.target.value)}
              placeholder="tests/test_foo.py::test_bar"
              className="w-full border border-slate-300 rounded-md p-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900 focus:border-transparent"
            />
          </div>

          <div>
            <label className="block text-sm font-semibold mb-1">Current Diff</label>
            <textarea 
              value={currentDiff}
              onChange={(e) => setCurrentDiff(e.target.value)}
              placeholder="git diff HEAD~1 HEAD"
              rows={4}
              className="w-full border border-slate-300 rounded-md p-2.5 text-sm font-mono text-xs focus:outline-none focus:ring-2 focus:ring-slate-900 focus:border-transparent"
            />
          </div>

          <div>
            <label className="block text-sm font-semibold mb-1">Stack Trace</label>
            <textarea 
              value={stackTrace}
              onChange={(e) => setStackTrace(e.target.value)}
              placeholder="Paste CI failure output here..."
              rows={6}
              className="w-full border border-slate-300 rounded-md p-2.5 text-sm font-mono text-xs focus:outline-none focus:ring-2 focus:ring-slate-900 focus:border-transparent"
            />
          </div>

          <div className="pt-4 border-t border-slate-100">
            <button 
              onClick={handleSubmit}
              disabled={isSubmitting}
              className="w-full bg-slate-900 text-white rounded-md py-3 font-semibold transition-colors hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSubmitting ? "Starting..." : "Run Analysis"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
