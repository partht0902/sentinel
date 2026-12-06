"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { RunDetail } from "../../../lib/types";
import { getRun, approveRun } from "../../../lib/api";
import { ClassificationBadge } from "../../../components/ClassificationBadge";
import { EvidencePanel } from "../../../components/EvidencePanel";

export default function ApproveRunPage() {
  const params = useParams();
  const id = params.id as string;

  const [run, setRun] = useState<RunDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;

    const fetchRun = async () => {
      try {
        const data = await getRun(id);
        setRun(data);
      } catch (err: unknown) {
        if (err instanceof Error && err.message.includes("404")) {
          setNotFound(true);
        }
      } finally {
        setLoading(false);
      }
    };

    fetchRun();
  }, [id]);

  const handleDecision = async (decision: "approved" | "rejected") => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      await approveRun(id, decision, notes);
      setSubmitSuccess(true);
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : "Failed to submit decision");
    } finally {
      setSubmitting(false);
    }
  };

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

  // Handle runs that are not awaiting approval
  if (run.status !== "awaiting_human_approval" && !submitSuccess) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-900 p-4">
        <div className="bg-white p-8 rounded-xl shadow-sm border border-slate-200 max-w-md text-center">
          {run.human_decision ? (
            <>
               <h1 className="text-2xl font-bold mb-2 text-slate-800">Already Decided</h1>
               <p className="text-slate-600 mb-6">
                 This run was already <strong className="uppercase">{run.human_decision}</strong>.
               </p>
            </>
          ) : (
            <>
               <h1 className="text-2xl font-bold mb-2 text-slate-800">Not Awaiting Approval</h1>
               <p className="text-slate-600 mb-6">
                 This run is currently in status: <strong className="font-mono">{run.status}</strong>.
               </p>
            </>
          )}
          <Link href={`/runs/${id}`} className="bg-slate-900 text-white px-6 py-2 rounded-md font-medium hover:bg-slate-800 transition-colors">
            View Run Details
          </Link>
        </div>
      </div>
    );
  }

  if (submitSuccess) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-900 p-4">
        <div className="bg-white p-8 rounded-xl shadow-sm border border-slate-200 max-w-md text-center">
          <h1 className="text-2xl font-bold mb-2 text-green-700">Decision Recorded</h1>
          <p className="text-slate-600 mb-6">Your approval decision has been submitted successfully.</p>
          <Link href={`/runs/${id}`} className="bg-slate-900 text-white px-6 py-2 rounded-md font-medium hover:bg-slate-800 transition-colors">
            Return to Run Details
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

        {/* Evidence Panel */}
        <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200">
          <h2 className="text-xl font-bold mb-4">Investigation Evidence</h2>
          <EvidencePanel run={run} />
        </div>

        {/* Proposed Fix Review */}
        {run.proposed_fix && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-indigo-200">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-xl font-bold text-indigo-900">Proposed Test Change</h2>
              {run.proposed_fix.requires_test_change && (
                <span className="bg-indigo-100 text-indigo-800 text-xs font-semibold px-2.5 py-0.5 rounded uppercase tracking-wider">
                  Test Change Required
                </span>
              )}
            </div>
            
            <p className="text-sm text-slate-800 mb-4 whitespace-pre-wrap">{run.proposed_fix.explanation}</p>
            
            <div className="rounded-md border border-slate-200 overflow-hidden">
              <div className="bg-slate-100 px-4 py-2 border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-600">
                Diff
              </div>
              <pre className="p-4 text-xs overflow-x-auto whitespace-pre-wrap bg-slate-50 font-mono text-slate-800">
                {run.proposed_fix.diff}
              </pre>
            </div>
          </div>
        )}

        {/* Human Approval Form (No <form> tag) */}
        <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200">
          <h2 className="text-xl font-bold mb-4">Your Decision</h2>
          
          {submitError && (
            <div className="p-4 bg-red-50 text-red-700 border border-red-200 rounded-md mb-6 text-sm">
              <strong className="font-bold block mb-1">Failed to submit decision:</strong>
              {submitError}
            </div>
          )}

          <div className="space-y-4">
            <div>
              <label htmlFor="notes" className="block text-sm font-medium text-slate-700 mb-1">
                Decision Notes (Optional)
              </label>
              <textarea 
                id="notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                disabled={submitting}
                className="w-full rounded-md border border-slate-300 p-3 shadow-sm focus:border-slate-500 focus:ring-slate-500 sm:text-sm text-slate-800 min-h-24" 
                placeholder="Provide reasoning for your approval or rejection..."
              />
            </div>
            
            <div className="flex gap-4 pt-4">
              <button
                onClick={() => handleDecision("approved")}
                disabled={submitting}
                className="flex-1 bg-green-600 text-white font-medium py-3 px-4 rounded-md hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-2 disabled:opacity-50 transition-colors"
              >
                {submitting ? "Submitting..." : "Approve"}
              </button>
              <button
                onClick={() => handleDecision("rejected")}
                disabled={submitting}
                className="flex-1 bg-red-600 text-white font-medium py-3 px-4 rounded-md hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-2 disabled:opacity-50 transition-colors"
              >
                {submitting ? "Submitting..." : "Reject"}
              </button>
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
