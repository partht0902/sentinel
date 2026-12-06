"""Standalone CLI for exercising SandboxRunner against a real repo, bypassing the
LangGraph node wrapper entirely.

Usage:
    python -m app.sandbox.manual_test <repo_path> <failing_test_node_id> [--n 5]

Example:
    python -m app.sandbox.manual_test /path/to/some/repo tests/test_foo.py::test_bar --n 5
"""

import argparse
import sys

from app.sandbox.runner import SandboxError, SandboxRunner


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manually rerun a failing pytest test in the Sentinel sandbox."
    )
    parser.add_argument("repo_path", help="Path to the repo under test")
    parser.add_argument(
        "failing_test", help="pytest node id, e.g. tests/test_foo.py::test_bar"
    )
    parser.add_argument("--n", type=int, default=5, help="Number of reruns (default: 5)")
    args = parser.parse_args()

    print(f"Running {args.failing_test!r} {args.n} time(s) against {args.repo_path!r} ...\n")

    runner = SandboxRunner()
    try:
        results = runner.run_n_times(args.repo_path, args.failing_test, args.n)
    except SandboxError as e:
        print(f"SANDBOX ERROR: {e}", file=sys.stderr)
        return 1

    total_duration = 0.0
    passed_count = 0

    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        total_duration += r["duration_seconds"]
        if r["passed"]:
            passed_count += 1
        print(f"  Run {r['run_number']}: {status}  ({r['duration_seconds']:.2f}s)")
        if not r["passed"]:
            print("    --- stdout tail ---")
            for line in r["stdout_tail"].splitlines()[-15:]:
                print(f"    {line}")

    total = len(results)
    failed_count = total - passed_count

    print(f"\nTotal duration: {total_duration:.2f}s")

    if passed_count == total:
        verdict = f"CONSISTENT — {passed_count}/{total} passed"
    elif failed_count == total:
        verdict = f"CONSISTENT — 0/{total} passed"
    else:
        verdict = f"MIXED RESULTS — {passed_count} passed, {failed_count} failed => flaky signal"

    print(verdict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
