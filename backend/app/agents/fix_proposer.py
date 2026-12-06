"""Fix Proposer node for Sentinel.

Invoked after a REGRESSION classification (or a failed verification loop) to propose
a code fix for the regression without touching the test files.
"""
import json
import os
import re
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
from app.utils import is_test_file

PROPOSER_SYSTEM_PROMPT = """You are an expert software engineer tasked with fixing a regression.
You are given a failing test case, the stack trace of the failure, the current diff of the repository, and the contents of the source files that were changed.
Your job is to propose a fix by modifying the SOURCE files only. You must NOT modify test files.
If this is a retry attempt, you will also be given the output of your previous failed attempts in the sandbox.

Output your proposed fix by specifying exact search and replace strings for the files you want to modify.
The `search_string` must match the file content EXACTLY, including whitespace and indentation.
The `replace_string` will be substituted in place of the `search_string`.
Keep your replacements focused and minimal.

You must also provide an explanation of why this fixes the regression."""

PROPOSER_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_fix_proposal",
        "description": "Submit a proposed code fix for the regression.",
        "parameters": {
            "type": "object",
            "properties": {
                "modifications": {
                    "type": "array",
                    "description": "List of file modifications.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "file_path": {
                                "type": "string",
                                "description": "Relative path to the source file being modified."
                            },
                            "search_string": {
                                "type": "string",
                                "description": "The exact string to search for and replace in the file. Must match exactly including whitespace."
                            },
                            "replace_string": {
                                "type": "string",
                                "description": "The string to replace the search string with."
                            }
                        },
                        "required": ["file_path", "search_string", "replace_string"]
                    }
                },
                "explanation": {
                    "type": "string",
                    "description": "Explanation of why this fix addresses the regression."
                }
            },
            "required": ["modifications", "explanation"]
        }
    }
}

_TRANSIENT_ERRORS = (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
_MAX_ATTEMPTS = 2

def extract_source_files(diff: str) -> list[str]:
    """Extracts modified file paths from a unified diff."""
    files = set()
    for match in re.finditer(r"^\+\+\+ (?:b/)?(.*)$", diff, re.MULTILINE):
        path = match.group(1).strip()
        if path != "/dev/null" and not is_test_file(path):
            files.add(path)
    return list(files)


def format_prompt_content(state: SentinelState, source_files: dict[str, str]) -> str:
    lines = []
    lines.append("## Failing Test")
    lines.append(state["failing_test"])
    lines.append("")
    lines.append("## Failure Stack Trace")
    lines.append(state["stack_trace"])
    lines.append("")
    lines.append("## Current Diff")
    lines.append(state.get("current_diff") or "(empty diff)")
    lines.append("")
    
    if source_files:
        lines.append("## Source Files Content")
        for path, content in source_files.items():
            lines.append(f"### {path}")
            lines.append("```python")
            lines.append(content)
            lines.append("```")
            lines.append("")

    if state.get("rerun_results") and state.get("retry_count", 0) > 0:
        lines.append("## Previous Failed Attempts in Sandbox")
        for res in state["rerun_results"]:
            lines.append(f"Attempt {res['run_number']}:")
            lines.append(res['stdout_tail'])
            lines.append("")

    return "\n".join(lines)


def propose_fix(state: SentinelState) -> dict:
    client = OpenAI(
        base_url=settings.OPENROUTER_BASE_URL,
        api_key=settings.OPENROUTER_API_KEY,
    )
    
    diff = state.get("current_diff", "")
    source_paths = extract_source_files(diff)
    
    source_files_content = {}
    for path in source_paths:
        try:
            abs_path = resolve_safe_path(state["repo_path"], path)
            with open(abs_path, "r", encoding="utf-8") as f:
                source_files_content[path] = f.read()
        except PathValidationError as e:
            raise RuntimeError(f"Invalid source file path in diff: {e}") from e
        except Exception as e:
            print(f"Warning: Could not read source file {path}: {e}")

    prompt_content = format_prompt_content(state, source_files_content)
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
                tool_choice={"type": "function", "function": {"name": "submit_fix_proposal"}},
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
            if tool_call.function.name != "submit_fix_proposal":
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


def fix_proposer_node(state: SentinelState) -> dict:
    try:
        result = propose_fix(state)
    except Exception as e:
        return {"error": f"Fix proposal failed: {e}"}

    return {
        "proposed_fix": {
            "modifications": result.get("modifications", []),
            "explanation": result.get("explanation", ""),
        },
        "status": "verifying_fix"
    }
