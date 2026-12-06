"""Verifies that every manifest.json entry's "failing_test" field actually names a
function that exists in the corresponding generated test file.

Run with:
    python -m app.eval.scenarios.verify_manifest

For each of the 17 scenarios, this:
  1. Parses "failing_test" into (test_file_relative_path, test_function_name)
  2. Opens <repo_relative_path>/<test_file_relative_path>
  3. Parses the file with ast and collects every top-level `def test_*` function name
  4. Reports MATCH if test_function_name is among them, otherwise MISMATCH (along
     with the actual test function names found in that file)

Exits with a non-zero status if any scenario is a MISMATCH, so this can be used as a
quick CI-style gate as well as a manual report.
"""

import ast
import json
import sys
from pathlib import Path

SCENARIOS_DIR = Path(__file__).resolve().parent


def _parse_failing_test(failing_test: str) -> tuple[str, str]:
    test_file_rel, _, func_name = failing_test.partition("::")
    if not func_name:
        raise ValueError(f"failing_test has no '::' separator: {failing_test!r}")
    return test_file_rel, func_name


def _find_test_functions(test_file_abs: Path) -> list[str]:
    """Returns every top-level function name defined in the file whose name starts
    with 'test' (matching what pytest itself would collect by default)."""
    source = test_file_abs.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(test_file_abs))
    return [
        node.name
        for node in ast.iter_child_nodes(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test")
    ]


def main() -> int:
    manifest_path = SCENARIOS_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    mismatches = []

    print(f"{'scenario_id':32} {'result':10} details")
    print("-" * 90)

    for entry in manifest:
        scenario_id = entry["scenario_id"]
        failing_test = entry["failing_test"]
        repo_relative_path = entry["repo_relative_path"]

        try:
            test_file_rel, func_name = _parse_failing_test(failing_test)
        except ValueError as e:
            print(f"{scenario_id:32} {'ERROR':10} {e}")
            mismatches.append((scenario_id, failing_test, None, str(e)))
            continue

        test_file_abs = SCENARIOS_DIR / repo_relative_path / test_file_rel

        if not test_file_abs.exists():
            detail = f"test file not found: {test_file_abs}"
            print(f"{scenario_id:32} {'ERROR':10} {detail}")
            mismatches.append((scenario_id, failing_test, None, detail))
            continue

        found_functions = _find_test_functions(test_file_abs)

        if func_name in found_functions:
            print(f"{scenario_id:32} {'MATCH':10} {failing_test}")
        else:
            detail = f"'{func_name}' not found (found: {found_functions})"
            print(f"{scenario_id:32} {'MISMATCH':10} {failing_test} -> {detail}")
            mismatches.append((scenario_id, failing_test, found_functions, detail))

    print()
    if mismatches:
        print(f"{len(mismatches)} mismatch(es) out of {len(manifest)} scenario(s).")
        return 1

    print(f"All {len(manifest)} scenarios MATCH.")
    return 0


if __name__ == "__main__":
    sys.exit(main())