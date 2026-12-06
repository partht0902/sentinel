import React from 'react';
import { GitCommitSummary, GitSourceFileEvidence, RunDetail } from '../lib/types';

export function EvidencePanel({ run }: { run: RunDetail }) {
  const hasRerunResults = run.rerun_results && run.rerun_results.length > 0;
  const gitEnv = run.git_evidence;
  
  return (
    <div className="space-y-8 mt-8 border-t border-slate-200 pt-8">
      {/* Rerun Results */}
      <section>
        <h3 className="text-lg font-semibold mb-3">Rerun Results</h3>
        {!hasRerunResults ? (
          <p className="text-slate-500 text-sm">No rerun results available.</p>
        ) : (
          <ul className="space-y-2">
            {run.rerun_results.map((res, i) => (
              <li key={i} className="flex items-center space-x-3 text-sm bg-slate-50 p-3 rounded-md border border-slate-200">
                <span className="font-medium text-slate-700">Run {res.run_number}</span>
                {res.passed ? (
                  <span className="text-green-600 font-bold flex items-center gap-1">✓ Passed</span>
                ) : (
                  <span className="text-red-600 font-bold flex items-center gap-1">✗ Failed</span>
                )}
                <span className="text-slate-500">{res.duration_seconds.toFixed(2)}s</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Git Evidence */}
      <section>
        <h3 className="text-lg font-semibold mb-3">Git Evidence</h3>
        {!gitEnv ? (
          <p className="text-slate-500 text-sm">Git evidence not gathered yet.</p>
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4">
              <div className={`p-4 rounded-md border ${gitEnv.diff_touches_test_file ? 'bg-amber-50 border-amber-200 text-amber-900' : 'bg-slate-50 border-slate-200 text-slate-700'}`}>
                <span className="block text-xs font-semibold uppercase tracking-wider mb-1">Touches Test File?</span>
                <span className="text-lg font-medium">{gitEnv.diff_touches_test_file ? 'Yes' : 'No'}</span>
              </div>
              <div className={`p-4 rounded-md border ${gitEnv.diff_touches_source_files ? 'bg-amber-50 border-amber-200 text-amber-900' : 'bg-slate-50 border-slate-200 text-slate-700'}`}>
                <span className="block text-xs font-semibold uppercase tracking-wider mb-1">Touches Source Files?</span>
                <span className="text-lg font-medium">{gitEnv.diff_touches_source_files ? 'Yes' : 'No'}</span>
              </div>
            </div>

            {gitEnv.test_file_path && (
              <div className="bg-slate-50 p-4 rounded-md border border-slate-200">
                <h4 className="font-semibold text-sm mb-2">Test File: <span className="font-mono text-slate-600">{gitEnv.test_file_path}</span></h4>
                {gitEnv.test_file_history && gitEnv.test_file_history.length > 0 ? (
                  <ul className="space-y-2 mt-2">
                    {gitEnv.test_file_history.map((c: GitCommitSummary, i: number) => (
                      <li key={i} className="text-xs">
                        <span className="font-mono text-slate-500 mr-2">{c.sha.substring(0, 7)}</span>
                        <span className="font-medium mr-2">{c.author}</span>
                        <span className="text-slate-400 mr-2">{(new Date(c.date)).toLocaleDateString()}</span>
                        <span className="text-slate-700">{c.message}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-500">No recent history.</p>
                )}
              </div>
            )}

            {gitEnv.source_files && gitEnv.source_files.length > 0 && (
              <div className="bg-slate-50 p-4 rounded-md border border-slate-200">
                <h4 className="font-semibold text-sm mb-2">Source Files</h4>
                <div className="space-y-4">
                  {gitEnv.source_files.map((sf: GitSourceFileEvidence, idx: number) => (
                    <div key={idx}>
                      <h5 className="text-xs font-medium text-slate-700 font-mono mb-1">{sf.path}</h5>
                      {sf.history && sf.history.length > 0 ? (
                        <ul className="space-y-1">
                          {sf.history.map((c: GitCommitSummary, i: number) => (
                            <li key={i} className="text-xs ml-4">
                              <span className="font-mono text-slate-500 mr-2">{c.sha.substring(0, 7)}</span>
                              <span className="font-medium mr-2">{c.author}</span>
                              <span className="text-slate-700">{c.message}</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-xs text-slate-500 ml-4">No recent history.</p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Classification Reasoning */}
      <section>
        <h3 className="text-lg font-semibold mb-3">Classification Reasoning</h3>
        {!run.classification_reasoning ? (
          <p className="text-slate-500 text-sm">Reasoning not available yet.</p>
        ) : (
          <div className="bg-slate-50 p-4 rounded-md border border-slate-200 space-y-4">
             <div>
                <span className="font-semibold text-sm">Confidence: </span>
                <span className="text-sm">{(run.classification_confidence !== null ? run.classification_confidence * 100 : 0).toFixed(0)}%</span>
             </div>
             <p className="text-sm text-slate-800">{run.classification_reasoning}</p>
             
             {run.classification_evidence_cited && run.classification_evidence_cited.length > 0 && (
               <div>
                  <span className="font-semibold text-sm block mb-2">Evidence Cited:</span>
                  <ul className="list-disc pl-5 text-sm text-slate-700 space-y-1">
                    {run.classification_evidence_cited.map((evidence, idx) => (
                      <li key={idx}>{evidence}</li>
                    ))}
                  </ul>
               </div>
             )}
          </div>
        )}
      </section>
      
      {/* Current Diff */}
      <section>
        <h3 className="text-lg font-semibold mb-3">Current Diff</h3>
        <details className="bg-slate-50 rounded-md border border-slate-200">
           <summary className="cursor-pointer font-medium p-3 text-sm hover:bg-slate-100 transition-colors">View Diff</summary>
           <pre className="p-3 text-xs overflow-x-auto whitespace-pre-wrap border-t border-slate-200">
             {run.current_diff || "No diff provided."}
           </pre>
        </details>
      </section>

      {/* Stack Trace */}
      <section>
        <h3 className="text-lg font-semibold mb-3">Stack Trace</h3>
        <details className="bg-slate-50 rounded-md border border-slate-200">
           <summary className="cursor-pointer font-medium p-3 text-sm hover:bg-slate-100 transition-colors">View Stack Trace</summary>
           <pre className="p-3 text-xs overflow-x-auto whitespace-pre-wrap border-t border-slate-200 text-red-700 bg-red-50">
             {run.stack_trace || "No stack trace provided."}
           </pre>
        </details>
      </section>
    </div>
  );
}
