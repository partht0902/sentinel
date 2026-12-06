"""Test Update Proposer node for Sentinel.

Invoked after a STALE_TEST classification to propose an updated test assertion
that reflects the intentionally changed behavior shown in the diff.
"""
import json
import os
import time

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from app.config import settings
from app.graph.state import SentinelState
from app.security import PathValidationError, resolve_safe_path

PROPOSER_SYSTEM_PROMPT = """Propose an updated test assertion that reflects the intentionally changed behavior shown in the diff. Output the proposed diff only - this will NOT be applied automatically. State explicitly which line(s) of the source diff justify this test change, so a human reviewer can verify your reasoning before approving."""

PROPOSER_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_test_update_proposal",
        "description": "Submit a proposed test update diff and justification.",
        "parameters": {
            "type": "object",
            "properties": {
                "proposed_diff": {
                    "type": "string", 
                    "description": "Unified diff of the proposed test change."
                },
                "justification": {
                    "type": "string", 
                    "description": "Explicit statement of which line(s) of the source diff justify this test change."
                },
            },
            "required": ["proposed_diff", "justification"],
        },
    },
}

_TRANSIENT_ERRORS = (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
_MAX_ATTEMPTS = 2

def format_prompt_content(state: SentinelState, test_file_content: str) -> str:
    lines = []
    lines.append("## Failing Test")
    lines.append(state["failing_test"])
    lines.append("")
    lines.append("## Current Diff (Intentional Behavior Change)")
    lines.append(state.get("current_diff") or "(empty diff)")
    lines.append("")
    lines.append("## Test File Content")
    lines.append(test_file_content)
    return "\n".join(lines)


def propose_test_update(state: SentinelState) -> dict:
    client = OpenAI(
        base_url=settings.OPENROUTER_BASE_URL,
        api_key=settings.OPENROUTER_API_KEY,
    )
    
    test_file_rel_path = state["failing_test"].split("::")[0]
    try:
        test_file_abs_path = resolve_safe_path(state["repo_path"], test_file_rel_path)
        with open(test_file_abs_path, "r", encoding="utf-8") as f:
            test_file_content = f.read()
    except PathValidationError as e:
        raise RuntimeError(f"Invalid test file path: {e}") from e
    except Exception as e:
        raise RuntimeError(f"Could not read test file {test_file_rel_path}: {e}")

    prompt_content = format_prompt_content(state, test_file_content)
    last_error: Exception | None = None

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            response = client.chat.completions.create(
                model=settings.CLASSIFIER_MODEL,
                temperature=0,
                max_tokens=1024,
                messages=[
                    {"role": "system", "content": PROPOSER_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt_content},
                ],
                tools=[PROPOSER_TOOL],
                tool_choice={"type": "function", "function": {"name": "submit_test_update_proposal"}},
            )
        except _TRANSIENT_ERRORS as e:
            last_error = e
            if attempt < _MAX_ATTEMPTS:
                time.sleep(2)
                continue
            raise RuntimeError(
                f"Proposer API call failed after {_MAX_ATTEMPTS} attempts: {e}"
            ) from e
        else:
            tool_calls = response.choices[0].message.tool_calls
            if not tool_calls:
                raise RuntimeError("Proposer response did not contain any tool calls.")

            tool_call = tool_calls[0]
            if tool_call.function.name != "submit_test_update_proposal":
                raise RuntimeError(
                    f"Proposer response called an unexpected tool: "
                    f"{tool_call.function.name!r}"
                )

            try:
                result = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError as e:
                raise RuntimeError(
                    f"Proposer tool call arguments were not valid JSON: {e}"
                ) from e

            return result

    raise RuntimeError(f"Proposer API call failed: {last_error}")


def test_update_proposer_node(state: SentinelState) -> dict:
    try:
        result = propose_test_update(state)
    except Exception as e:
        return {"error": f"Test update proposal failed: {e}"}

    return {
        "proposed_fix": {
            "diff": result["proposed_diff"],
            "explanation": result["justification"],
            "requires_test_change": True,
        },
        "requires_human_approval": True,
        "status": "awaiting_human_approval"
    }
