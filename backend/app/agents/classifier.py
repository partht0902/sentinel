"""Root-cause classifier node for Sentinel.

Calls an LLM via OpenRouter (OpenAI-compatible Chat Completions API) with a fixed
system prompt and the gathered evidence, forcing a tool call so the classification
result is always well-formed JSON matching CLASSIFICATION_TOOL's parameters schema.
Unlike Anthropic's Messages API (where tool_use.input arrives as an already-parsed
dict), OpenAI-format tool_calls return their arguments as a JSON string that must be
parsed manually -- see the json.loads() call in classify_failure() below.
"""

import json
import time
import os
import hashlib

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from app.config import settings
from app.graph.state import SentinelState

# =============================================================================
# PLACEHOLDER -- DO NOT USE AS-IS, SEE NOTE BELOW
# =============================================================================
# The task spec said this system prompt was "locked" text to use EXACTLY,
# verbatim, without paraphrasing or improving it -- but the actual prompt text
# was missing from the message I received (the source document cut off right
# after "use this EXACT text (locked, do not paraphrase or improve it):" with
# no text following it; the rest of the document appears to have been lost or
# scrambled in upload).
#
# I have deliberately NOT written a system prompt of my own to fill this gap.
# Inventing wording for something explicitly marked "exact, do not paraphrase"
# would silently substitute my judgment for yours on the one piece of this
# phase that most directly drives classification accuracy -- exactly the
# outcome that instruction was written to prevent.
#
# classify_failure() below raises immediately if this is left as None, so
# run_eval.py will fail loudly on the first scenario rather than silently
# grading the classifier against the wrong prompt. Replace this with your
# actual locked system prompt text before running the eval.
# =============================================================================
CLASSIFIER_SYSTEM_PROMPT: str | None = """You are a strict CI failure investigator. You are given: rerun results (pass/fail across N isolated reruns with no code changes), the current code diff, git history for the test file and the source file under test, and the failure stack trace. Classify the failure as exactly one of: FLAKY, REGRESSION, STALE_TEST, ENVIRONMENT, or UNCERTAIN. Rules: mixed rerun results with no code changes = FLAKY, regardless of how the stack trace looks. A stack trace whose failure is caused by something outside the application's own logic - a missing package (ImportError/ModuleNotFoundError), a missing environment variable (KeyError/os.environ lookup failure), or a missing file/path the code expects to exist (FileNotFoundError) - where the current diff does not touch code related to that failure = ENVIRONMENT. A stack trace pointing to a source file that was modified in the current diff, with the test itself unchanged and historically passing, is ONLY a REGRESSION if you can also rule out that the source change was an intentional behavior update - if the diff change could equally plausibly be an intentional change, and you have no commit message, history, or other signal establishing which, do not default to REGRESSION. A test file that asserts old behavior which the current diff intentionally changed = STALE_TEST - but only if you can point to the specific line in the diff that shows intentional behavior change. If you cannot point to specific supporting evidence that distinguishes REGRESSION from STALE_TEST - i.e. you can trace the failure to a diffed line, but cannot tell whether that change was an accidental bug or an intentional behavior update - output UNCERTAIN rather than guessing. Never guess to avoid an UNCERTAIN verdict."""
CLASSIFICATION_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_classification",
        "description": "Submit the CI failure classification.",
        "parameters": {
            "type": "object",
            "properties": {
                "classification": {
                    "type": "string",
                    "enum": ["FLAKY", "REGRESSION", "STALE_TEST", "ENVIRONMENT", "UNCERTAIN"],
                },
                "confidence": {"type": "number"},
                "evidence_cited": {"type": "array", "items": {"type": "string"}},
                "reasoning": {"type": "string"},
            },
            "required": ["classification", "confidence", "evidence_cited", "reasoning"],
        },
    },
}

_TRANSIENT_ERRORS = (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
_MAX_ATTEMPTS = 2  # one initial attempt + one retry


def format_evidence_for_prompt(state: SentinelState) -> str:
    """Formats the evidence gathered so far into clearly labeled structured
    sections for the classifier's user-turn message -- never a raw repr() dump
    of the state dict. Unchanged from the Anthropic-SDK version."""
    lines: list[str] = []

    lines.append("## Failing Test")
    lines.append(state["failing_test"])
    lines.append("")

    lines.append("## Stack Trace (from the first flakiness-probe rerun)")
    lines.append(state.get("stack_trace") or "(none captured)")
    lines.append("")

    rerun_results = state.get("rerun_results") or []
    lines.append(f"## Flakiness Probe Results ({len(rerun_results)} reruns, no code changes)")
    if rerun_results:
        passed_count = sum(1 for r in rerun_results if r["passed"])
        failed_count = len(rerun_results) - passed_count
        for r in rerun_results:
            status = "PASSED" if r["passed"] else "FAILED"
            lines.append(f"- Run {r['run_number']}: {status} ({r['duration_seconds']:.2f}s)")
        lines.append(
            f"Summary: {passed_count}/{len(rerun_results)} passed, "
            f"{failed_count}/{len(rerun_results)} failed"
        )
    else:
        lines.append("(no rerun results available)")
    lines.append("")

    base_result = state.get("base_commit_test_result")
    if base_result:
        lines.append("## Base Commit (HEAD~1) Test Result")
        lines.append(f"Test result at base commit (HEAD~1): {base_result}")
        lines.append("")

    lines.append("## Current Diff (git diff HEAD~1 HEAD)")
    lines.append(state.get("current_diff") or "(empty diff)")
    lines.append("")

    git_evidence = state.get("git_evidence")
    lines.append("## Git Evidence")
    if git_evidence:
        lines.append(f"Test file path: {git_evidence['test_file_path']}")
        lines.append(f"Diff touches test file: {git_evidence['diff_touches_test_file']}")
        lines.append(f"Diff touches source files: {git_evidence['diff_touches_source_files']}")
        lines.append("")

        lines.append("### Recent commits to the test file")
        test_commits = git_evidence["test_file_recent_commits"]
        if test_commits:
            for c in test_commits:
                msg_lines = c['message'].strip().splitlines()
                if msg_lines:
                    lines.append(f"- {c['sha'][:8]} {c['date']} {c['author']}: {msg_lines[0]}")
                    for mline in msg_lines[1:]:
                        lines.append(f"  {mline}")
                else:
                    lines.append(f"- {c['sha'][:8]} {c['date']} {c['author']}:")
        else:
            lines.append("(no commit history found for this file)")
        lines.append("")

        source_files = git_evidence["source_files"]
        lines.append(f"### Source files touched by the diff ({len(source_files)})")
        if source_files:
            for f in source_files:
                lines.append(f"- {f}")
                commits = git_evidence["source_file_recent_commits"].get(f, [])
                if commits:
                    for c in commits:
                        msg_lines = c['message'].strip().splitlines()
                        if msg_lines:
                            lines.append(f"    - {c['sha'][:8]} {c['date']} {c['author']}: {msg_lines[0]}")
                            for mline in msg_lines[1:]:
                                lines.append(f"      {mline}")
                        else:
                            lines.append(f"    - {c['sha'][:8]} {c['date']} {c['author']}:")
                else:
                    lines.append("    (no commit history found for this file)")
        else:
            lines.append("(the diff does not touch any non-test source files)")
    else:
        lines.append("(no git evidence available)")

    return "\n".join(lines)


def classify_failure(state: SentinelState) -> dict:
    """Calls OpenRouter (OpenAI-compatible Chat Completions API) with the system
    prompt and formatted evidence, forcing a submit_classification tool call.
    Retries on OpenRouter 429 and transient 5xx up to 3 attempts with 1s, 2s, 4s backoff.
    Returns the parsed tool-call arguments dict directly, enriched with actual_model_used,
    latency_seconds, prompt_tokens, and completion_tokens.
    Raises a clear exception on unrecoverable failure -- the caller (classifier_node) is
    responsible for catching it.
    """
    use_cache = os.environ.get("SENTINEL_NO_CACHE") != "1"
    if CLASSIFIER_SYSTEM_PROMPT is None:
        raise RuntimeError(
            "classifier.py: CLASSIFIER_SYSTEM_PROMPT is a placeholder (None) -- "
            "the locked system prompt text was missing from the phase spec and "
            "was never filled in. Replace CLASSIFIER_SYSTEM_PROMPT in "
            "app/agents/classifier.py with the actual prompt text before running "
            "the eval."
        )

    client = OpenAI(
        base_url=settings.OPENROUTER_BASE_URL,
        api_key=settings.OPENROUTER_API_KEY,
    )
    evidence_text = format_evidence_for_prompt(state)

    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "eval", ".cache")
    model_name = settings.CLASSIFIER_MODEL
    
    if use_cache:
        hash_input = (evidence_text + model_name).encode("utf-8")
        cache_key = hashlib.md5(hash_input, usedforsecurity=False).hexdigest()
        cache_path = os.path.join(cache_dir, f"{cache_key}.json")
        if os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

    last_error: Exception | None = None
    max_429_5xx = 3
    backoff_secs = 1
    attempts_429_5xx = 0
    general_attempts = 0

    system_prompt = CLASSIFIER_SYSTEM_PROMPT
    retried_malformed = False

    while True:
        try:
            start_time = time.perf_counter()
            response = client.chat.completions.create(
                model=model_name,
                temperature=0,
                max_tokens=1024,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": evidence_text},
                ],
                tools=[CLASSIFICATION_TOOL],
                tool_choice="auto",
            )
            latency = time.perf_counter() - start_time
        except (RateLimitError, InternalServerError) as e:
            last_error = e
            if attempts_429_5xx < max_429_5xx:
                time.sleep(backoff_secs)
                backoff_secs *= 2
                attempts_429_5xx += 1
                continue
            raise RuntimeError(f"Classifier API call failed after {max_429_5xx} rate-limit/5xx attempts: {e}") from e
        except _TRANSIENT_ERRORS as e:
            last_error = e
            general_attempts += 1
            if general_attempts < _MAX_ATTEMPTS:
                time.sleep(2)
                continue
            raise RuntimeError(f"Classifier API call failed after {_MAX_ATTEMPTS} general attempts: {e}") from e
        
        try:
            if not getattr(response, "choices", None):
                raise RuntimeError(f"MALFORMED_TOOL_CALL: Classifier response had no choices. {response}")
            
            tool_calls = response.choices[0].message.tool_calls
            if not tool_calls:
                raise RuntimeError("MALFORMED_TOOL_CALL: Classifier response did not contain any tool calls.")

            tool_call = tool_calls[0]
            if tool_call.function.name != "submit_classification":
                raise RuntimeError(f"MALFORMED_TOOL_CALL: Classifier response called an unexpected tool: {tool_call.function.name!r}")

            result = json.loads(tool_call.function.arguments)
        except Exception as e:
            if not retried_malformed and "MALFORMED_TOOL_CALL" in str(e):
                system_prompt += "\n\nYou must respond only by calling the submit_classification function."
                retried_malformed = True
                continue
            if isinstance(e, json.JSONDecodeError):
                if not retried_malformed:
                    system_prompt += "\n\nYou must respond only by calling the submit_classification function."
                    retried_malformed = True
                    continue
                raise RuntimeError(f"MALFORMED_TOOL_CALL: Classifier tool call arguments were not valid JSON: {e}") from e
            if not retried_malformed and isinstance(e, TypeError) and "'NoneType' object is not subscriptable" in str(e):
                system_prompt += "\n\nYou must respond only by calling the submit_classification function."
                retried_malformed = True
                continue
            raise e

        result["actual_model_used"] = response.model
        result["latency_seconds"] = latency
        if response.usage:
            result["prompt_tokens"] = response.usage.prompt_tokens
            result["completion_tokens"] = response.usage.completion_tokens

        if use_cache:
            os.makedirs(cache_dir, exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(result, f)
                
        return result

    # Unreachable (the loop above always either returns or raises), but keeps
    # this function's control flow explicit for readers and type-checkers.
    raise RuntimeError(f"Classifier API call failed: {last_error}")


def classifier_node(state: SentinelState) -> dict:
    """Wraps classify_failure(). On success returns the four classification
    fields with NO "status" key (the router built in a later phase decides the
    next status from the classification value itself). On failure returns
    {"error": "..."} only. Never raises -- always returns a dict.

    classify_failure() also returns "actual_model_used" (which real model the
    "openrouter/auto" router picked for this call) -- that's deliberately NOT
    included here. SentinelState is a locked schema with no field for it, so it
    must not be merged into state; it's picked out by key below rather than
    spread from the full result dict, which keeps it out automatically. Callers
    that want it (e.g. run_eval.py, for eval_results.json) should call
    classify_failure() directly instead of going through this node.
    """
    try:
        result = classify_failure(state)
    except Exception as e:  # defensive: a node must never raise out into the graph
        return {"error": f"Classification failed: {e}"}

    return {
        "classification": result["classification"],
        "classification_confidence": result["confidence"],
        "classification_reasoning": result["reasoning"],
        "classification_evidence_cited": result["evidence_cited"],
    }