"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { RunDetail } from "../../../lib/types";
import { getRun } from "../../../lib/api";
import { ClassificationBadge } from "../../../components/ClassificationBadge";
import { EvidencePanel } from "../../../components/EvidencePanel";

export default function RunDetailsPage() {
  const params = useParams();
  const id = params.id as string;

  const [run, setRun] = useState<RunDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    if (!id) return;

    const fetchRun = async () => {
      try {
        const data = await getRun(id);
        setRun(data);
        setLoading(false);

        // Stop polling if we reached a terminal state
        if (data.status.startsWith("done_") || data.status === "error") {
          clearInterval(intervalId);
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.message.includes("404")) {
          setNotFound(true);
        }
        setLoading(false);
        // Clear interval on error (e.g., network failure or 404)
        clearInterval(intervalId);
      }
    };

    fetchRun();
    const intervalId = setInterval(fetchRun, 2000);

    return () => clearInterval(intervalId);
  }, [id]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-900">
        <div className="flex flex-col items-center">
          <div className="animate-spin h-8 w-8 border-4 border-slate-900 border-t-transparent rounded-full mb-4" />
          <p className="text-slate-600 font-medium">Loading Run Details...</p>
        </div>
      </div>
    );
  }

  if (notFound || !run) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-900">
        <div className="bg-white p-8 rounded-xl shadow-sm border border-slate-200 max-w-md text-center">
          <h1 className="text-2xl font-bold mb-2">Run Not Found</h1>
          <p className="text-slate-600 mb-6">We couldn&apos;t find a Sentinel run with ID <span className="font-mono text-sm bg-slate-100 px-1 rounded">{id}</span>.</p>
          <Link href="/analyze" className="bg-slate-900 text-white px-6 py-2 rounded-md font-medium hover:bg-slate-800 transition-colors">
            Start New Analysis
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 p-8 font-[family-name:var(--font-geist-sans)] text-slate-900 pb-20">
      <div className="max-w-4xl mx-auto space-y-8 pt-8">
        {/* Header */}
        <div>
          <div className="flex items-start justify-between mb-2">
            <h1 className="text-2xl font-bold font-mono break-all pr-4">{run.failing_test}</h1>
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium bg-slate-200 text-slate-700 px-3 py-1 rounded-md capitalize">
                Status: {run.status.replace(/_/g, ' ')}
              </span>
              <ClassificationBadge classification={run.classification} status={run.status} />
            </div>
          </div>
          <p className="text-slate-500 font-mono text-sm">Repo: {run.repo_path}</p>
        </div>

        {/* Human Approval Notice */}
        {run.status === "awaiting_human_approval" && (
          <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg flex items-center justify-between">
            <div>
              <p className="font-semibold text-amber-900 mb-1">Human Approval Required</p>
              <p className="text-sm text-amber-800">This run has proposed a test change and requires human review.</p>
            </div>
            <Link href={`/approve/${run.run_id}`} className="bg-amber-600 text-white px-4 py-2 rounded font-medium text-sm hover:bg-amber-700 transition-colors whitespace-nowrap ml-4">
              Review & Approve
            </Link>
          </div>
        )}

        {/* Evidence Panel */}
        <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200">
          <h2 className="text-xl font-bold mb-4">Investigation Evidence</h2>
          <EvidencePanel run={run} />
        </div>

        {/* Proposed Fix */}
        {run.proposed_fix && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-xl font-bold">Proposed Fix</h2>
              {run.proposed_fix.requires_test_change && (
                <span className="bg-purple-100 text-purple-800 text-xs font-semibold px-2.5 py-0.5 rounded uppercase tracking-wider">
                  Test Change Required
                </span>
              )}
            </div>
            
            <p className="text-sm text-slate-800 mb-4 whitespace-pre-wrap">{run.proposed_fix.explanation}</p>
            
            <div className="rounded-md border border-slate-200 overflow-hidden">
              <div className="bg-slate-100 px-4 py-2 border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-600">
                Diff
              </div>
              <pre className="p-4 text-xs overflow-x-auto whitespace-pre-wrap bg-slate-50 font-mono">
                {run.proposed_fix.diff}
              </pre>
            </div>
          </div>
        )}

        {/* Final Report */}
        {run.final_report && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200">
            <h2 className="text-xl font-bold mb-4">Final Report</h2>
            <pre className="p-4 text-sm overflow-x-auto whitespace-pre-wrap bg-slate-50 rounded-md border border-slate-200 font-mono">
              {run.final_report}
            </pre>
          </div>
        )}

        {/* Error State */}
        {run.error && (
          <div className="bg-red-50 p-6 rounded-xl shadow-sm border border-red-200">
            <h2 className="text-xl font-bold mb-4 text-red-800">Error</h2>
            <pre className="p-4 text-sm overflow-x-auto whitespace-pre-wrap bg-white rounded-md border border-red-100 text-red-700 font-mono">
              {run.error}
            </pre>
          </div>
        )}
        
      </div>
    </div>
  );
}
