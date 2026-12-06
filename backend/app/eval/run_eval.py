"""Runs Sentinel's classifier against all 17 ground-truth scenarios and reports
accuracy plus a confusion matrix.

Calls the already-built node functions directly, in sequence, as plain Python
function calls -- there's no LangGraph wiring yet (that's a later phase).

Run with:
    python -m app.eval.run_eval
"""

import json
import subprocess
import sys
from pathlib import Path

from app.agents.classifier import classify_failure
from app.agents.deterministic_rules import apply_deterministic_rules
from app.agents.evidence_gatherer import evidence_gatherer_node
from app.agents.base_commit_prober import base_commit_prober_node
from app.agents.flakiness_prober import flakiness_prober_node
from app.graph.state import SentinelState

SCENARIOS_DIR = Path(__file__).resolve().parent / "scenarios"
RESULTS_PATH = Path(__file__).resolve().parent / "eval_results.json"
CATEGORIES = ["FLAKY", "REGRESSION", "STALE_TEST", "ENVIRONMENT", "UNCERTAIN"]


def _get_current_diff(repo_path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_path), "diff", "HEAD~1", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def _node_error(update: dict) -> str | None:
    """Returns the error message if a node update signals failure, else None.
    Handles both error conventions in use across nodes:
      - older (flakiness_prober_node): {"status": "pending", "error": "..."}
      - newer (evidence_gatherer_node): {"error": "..."} only
    Either way, presence of the "error" key is the signal -- the "status" key's
    presence/absence doesn't change whether this counts as a failure.
    """
    return update.get("error")


def _fresh_state(scenario_id: str, repo_path: Path, failing_test: str, current_diff: str) -> SentinelState:
    return {
        "run_id": scenario_id,
        "repo_path": str(repo_path),
        "failing_test": failing_test,
        "stack_trace": "",
        "current_diff": current_diff,
        "rerun_results": [],
        "git_evidence": None,
        "classification": None,
        "classification_confidence": None,
        "classification_reasoning": None,
        "classification_evidence_cited": None,
        "retry_count": 0,
        "max_retries": 3,
        "proposed_fix": None,
        "fix_verified": None,
        "requires_human_approval": False,
        "human_decision": None,
        "status": "pending",
        "error": None,
    }


def run_scenario(entry: dict) -> dict:
    """Runs the flakiness_prober -> evidence_gatherer -> classifier pipeline for
    one scenario. Returns a dict with either the classification result (plus
    actual_model_used) or a "pipeline_error" key if any node failed before
    classification completed.

    Calls classify_failure() directly instead of going through classifier_node,
    so we get the full result dict including "actual_model_used" (which real
    model OpenRouter's "openrouter/auto" router picked for this call) -- a field
    classifier_node deliberately strips before merging into SentinelState, since
    the state schema is locked and has no field for it. We build the
    state-merge dict ourselves here, using the same key mapping classifier_node
    uses internally, so state still merges correctly for any downstream logic in
    this script.
    """
    scenario_id = entry["scenario_id"]
    repo_path = (SCENARIOS_DIR / entry["repo_relative_path"]).resolve()
    failing_test = entry["failing_test"]

    current_diff = _get_current_diff(repo_path)
    state = _fresh_state(scenario_id, repo_path, failing_test, current_diff)

    update = flakiness_prober_node(state)
    state.update(update)
    err = _node_error(update)
    if err:
        return {"scenario_id": scenario_id, "ground_truth": entry["category"], "pipeline_error": f"flakiness_prober: {err}"}

    if not state["rerun_results"]:
        return {
            "scenario_id": scenario_id,
            "ground_truth": entry["category"],
            "pipeline_error": "flakiness_prober returned no rerun_results",
        }

    state["stack_trace"] = state["rerun_results"][0]["stdout_tail"]

    update = evidence_gatherer_node(state)
    state.update(update)
    err = _node_error(update)
    if err:
        return {"scenario_id": scenario_id, "ground_truth": entry["category"], "pipeline_error": f"evidence_gatherer: {err}"}

    update = base_commit_prober_node(state)
    state.update(update)
    err = _node_error(update)
    if err:
        return {"scenario_id": scenario_id, "ground_truth": entry["category"], "pipeline_error": f"base_commit_prober: {err}"}

    # Mode 1: Rules-only
    rules_result = apply_deterministic_rules(state)
    if not rules_result:
        rules_result = {
            "classification": "UNCERTAIN",
            "confidence": 1.0,
            "evidence_cited": ["no deterministic rule fired"],
            "reasoning": "Fallback to UNCERTAIN because no deterministic rule fired.",
            "actual_model_used": "rules_only_fallback"
        }

    # Mode 2: LLM-only
    try:
        llm_result = classify_failure(state)
    except Exception as e:
        return {"scenario_id": scenario_id, "ground_truth": entry["category"], "pipeline_error": f"classifier: {e}"}

    # Mode 3: Rules + LLM
    rules_llm_result = apply_deterministic_rules(state)
    if not rules_llm_result:
        rules_llm_result = llm_result

    def format_result(res, mode_name):
        return {
            "scenario_id": scenario_id,
            "ground_truth": entry["category"],
            "predicted": res["classification"],
            "confidence": res["confidence"],
            "reasoning": res["reasoning"],
            "evidence_cited": res["evidence_cited"],
            "actual_model_used": res.get("actual_model_used"),
            "latency_seconds": res.get("latency_seconds"),
            "prompt_tokens": res.get("prompt_tokens"),
            "completion_tokens": res.get("completion_tokens"),
            "base_commit_test_result": state.get("base_commit_test_result"),
            "correct": res["classification"] == entry["category"],
            "pipeline_error": None,
            "mode": mode_name
        }

    return {
        "scenario_id": entry["scenario_id"],
        "split": entry.get("split", "dev"),
        "rules_only": format_result(rules_result, "rules_only"),
        "llm_only": format_result(llm_result, "llm_only"),
        "rules_llm": format_result(rules_llm_result, "rules_llm")
    }

import random

def _calculate_bootstrap_ci(scored: list[dict], mode_key: str, n_iterations: int = 1000) -> tuple[float, float]:
    if not scored:
        return 0.0, 0.0
    n = len(scored)
    accuracies = []
    for _ in range(n_iterations):
        sample = random.choices(scored, k=n)
        correct = sum(1 for r in sample if r[mode_key]["correct"])
        accuracies.append(correct / n)
    accuracies.sort()
    lower_idx = int(n_iterations * 0.025)
    upper_idx = int(n_iterations * 0.975)
    return accuracies[lower_idx], accuracies[upper_idx]



def _print_results_table(results_list: list[dict]) -> None:
    print("\n=== Results ===")
    header = f"{'scenario_id':32} {'ground_truth':14} | {'rules_only':12} {'llm_only':12} {'rules+llm':12}"
    print(header)
    print("-" * len(header))
    for r in results_list:
        if "pipeline_error" in r:
            print(f"{r['scenario_id']:32} {r.get('ground_truth', '-'):14} | {'PIPELINE ERROR'}")
        else:
            gt = r["rules_only"]["ground_truth"]
            ro = f"{r['rules_only']['predicted']:12}"
            lo = f"{r['llm_only']['predicted']:12}"
            rl = f"{r['rules_llm']['predicted']:12}"
            print(f"{r['rules_only']['scenario_id']:32} {gt:14} | {ro} {lo} {rl}")

def _build_confusion_matrix(scored: list[dict], mode_key: str) -> dict:
    matrix = {gt: {pred: 0 for pred in CATEGORIES} for gt in CATEGORIES}
    for r in scored:
        gt = r[mode_key]["ground_truth"]
        pred = r[mode_key]["predicted"]
        matrix.setdefault(gt, {}).setdefault(pred, 0)
        matrix[gt][pred] += 1
    return matrix


def _print_confusion_matrix(matrix: dict, label: str) -> None:
    print(f"\n=== Confusion Matrix: {label} (rows = ground truth, columns = predicted) ===")
    col_header = "".join(f"{c:14}" for c in CATEGORIES)
    print(f"{'':16}{col_header}")
    for gt in CATEGORIES:
        row = "".join(f"{matrix.get(gt, {}).get(pred, 0):<14}" for pred in CATEGORIES)
        print(f"{gt:16}{row}")

def _print_precision_recall(matrix: dict, label: str) -> dict:
    print(f"\n=== Precision & Recall: {label} ===")
    header = f"{'Category':16}{'Precision':12}{'Recall':12}"
    print(header)
    print("-" * len(header))
    metrics = {}
    for cat in CATEGORIES:
        tp = matrix.get(cat, {}).get(cat, 0)
        fp = sum(matrix.get(other, {}).get(cat, 0) for other in CATEGORIES if other != cat)
        fn = sum(matrix.get(cat, {}).get(other, 0) for other in CATEGORIES if other != cat)
        
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        metrics[cat] = {"precision": precision, "recall": recall}
        
        print(f"{cat:16}{precision:.1%}      {recall:.1%}")
    return metrics

def main() -> int:
    import sys, os
    if "--no-cache" in sys.argv:
        os.environ["SENTINEL_NO_CACHE"] = "1"
        
    manifest_path = SCENARIOS_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    results = []
    malformed_calls = 0
    
    for entry in manifest:
        print(f"Running scenario: {entry['scenario_id']} ...", flush=True)
        result = run_scenario(entry)
        results.append(result)
        if "pipeline_error" in result:
            if "MALFORMED_TOOL_CALL" in result["pipeline_error"]:
                malformed_calls += 1
            print(f"  PIPELINE ERROR: {result['pipeline_error']}")
        else:
            print(
                f"  ground_truth={result['rules_only']['ground_truth']}\n"
                f"    rules_only={result['rules_only']['predicted']}\n"
                f"    llm_only={result['llm_only']['predicted']}\n"
                f"    rules+llm={result['rules_llm']['predicted']}"
            )
        import time
        time.sleep(3.5)
    scored = [r for r in results if "pipeline_error" not in r]
    pipeline_errors = [r for r in results if "pipeline_error" in r]

    _print_results_table(results)

    modes = [("rules_only", "Rules Only"), ("llm_only", "LLM Only"), ("rules_llm", "Rules + LLM")]
    mode_accuracies = {}
    mode_metrics = {}
    
    for split_filter, split_label in [(None, "All"), ("dev", "Dev"), ("test", "Test")]:
        split_scored = [r for r in scored if not split_filter or r.get("split") == split_filter]
        if not split_scored:
            continue
        print(f"\n================ Split: {split_label} ({len(split_scored)} scenarios) ================")
        
        for mode_key, mode_label in modes:
            matrix = _build_confusion_matrix(split_scored, mode_key)
            _print_confusion_matrix(matrix, mode_label)
            
            metrics = _print_precision_recall(matrix, mode_label)
            mode_metrics.setdefault(split_label, {})[mode_key] = metrics
            
            correct_count = sum(1 for r in split_scored if r[mode_key]["correct"])
            total_scored = len(split_scored)
            acc = correct_count / total_scored if total_scored else 0.0
            lower_ci, upper_ci = _calculate_bootstrap_ci(split_scored, mode_key)
            
            mode_accuracies.setdefault(split_label, {})[mode_key] = {
                "accuracy": acc,
                "bootstrap_ci_95": (lower_ci, upper_ci)
            }
            print(f"Accuracy ({mode_label}): {correct_count}/{total_scored} = {acc:.1%} (95% CI: {lower_ci:.1%} - {upper_ci:.1%})")

    print(f"\nPipeline errors (excluded from accuracy, reported separately): {len(pipeline_errors)}")
    for r in pipeline_errors:
        print(f"  {r['scenario_id']}: {r['pipeline_error']}")
        
    print(f"\nMalformed tool-call failures: {malformed_calls}")

    output = {
        "results": results,
        "accuracies": mode_accuracies,
        "metrics": mode_metrics,
        "total_scored": len(scored),
        "pipeline_error_count": len(pipeline_errors),
        "malformed_tool_call_count": malformed_calls,
    }
    RESULTS_PATH.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"\nFull detailed results saved to {RESULTS_PATH}")

    return 0


if __name__ == "__main__":
    sys.exit(main())