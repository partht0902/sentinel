import os
import re
import shlex
import sys
import subprocess
import json
import shutil
import tempfile
from pathlib import Path

# Need access to the sandbox code to validate
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

REPOS = [
    {"url": "https://github.com/pallets/markupsafe.git", "name": "markupsafe"},
    {"url": "https://github.com/pallets/jinja.git", "name": "jinja"},
    {"url": "https://github.com/psf/requests.git", "name": "requests"},
    {"url": "https://github.com/urllib3/urllib3.git", "name": "urllib3"},
    {"url": "https://github.com/pallets/flask.git", "name": "flask"},
    {"url": "https://github.com/marshmallow-code/marshmallow.git", "name": "marshmallow"},
    {"url": "https://github.com/tqdm/tqdm.git", "name": "tqdm"},
    {"url": "https://github.com/pallets/click.git", "name": "click"}
]

_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")


def run_cmd(cmd: list[str], cwd: Path | str | None = None):
    return subprocess.run(cmd, cwd=cwd, shell=False, capture_output=True, text=True)


def _is_safe_rel_test(path: str) -> bool:
    return bool(path) and not path.startswith("/") and ".." not in Path(path).parts


def main():
    scenarios_dir = Path(__file__).parent / "scenarios"
    manifest_path = scenarios_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Remove existing real_world scenarios for idempotency
    manifest = [m for m in manifest if m.get("split") != "real_world"]

    # Clean up old real_world dirs
    for d in scenarios_dir.glob("*_real_world"):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)

    found_scenarios = []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for repo in REPOS:
            print(f"Processing {repo['name']}...")
            repo_dir = tmp / repo["name"]
            run_cmd(["git", "clone", "--depth", "100", repo["url"], repo["name"]], cwd=tmp)

            # Find commits that mention "fix" and "test"
            res = run_cmd(
                ["git", "log", "--grep=fix", "--grep=test", "-i", "--all-match", "--pretty=format:%H|%s", "-n", "5"],
                cwd=repo_dir,
            )
            commits = res.stdout.strip().split("\n")

            for line in commits:
                if not line or "|" not in line:
                    continue
                commit_hash, msg = line.split("|", 1)
                if not _SHA_RE.match(commit_hash):
                    continue

                # Check which files were modified
                res_files = run_cmd(
                    ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", commit_hash],
                    cwd=repo_dir,
                )
                files = res_files.stdout.strip().split("\n")

                test_files = [f for f in files if "test" in f.lower() and f.endswith(".py") and _is_safe_rel_test(f)]
                if not test_files:
                    continue

                test_file = test_files[0]

                # We need to extract the state BEFORE the fix (HEAD~1)
                scenario_id = f"{repo['name']}_real_world_{commit_hash[:7]}"
                target_repo_path = scenarios_dir / scenario_id / "repo"

                print(f"  Found candidate: {scenario_id} - {msg}")

                target_repo_path.mkdir(parents=True, exist_ok=True)

                # Clone the repo into the scenario dir and checkout the broken commit
                run_cmd(["git", "clone", str(repo_dir), str(target_repo_path)])
                run_cmd(["git", "checkout", f"{commit_hash}~1"], cwd=target_repo_path)

                # Validate it reproduces a failure in the sandbox
                inner_cmd = f"pip install pytest && pip install -e . && pytest {shlex.quote(test_file)}"
                test_cmd = [
                    "docker", "run", "--rm",
                    "-v", f"{target_repo_path}:/app",
                    "-w", "/app",
                    "python:3.9-slim",
                    "bash", "-c", inner_cmd,
                ]

                print(f"    Validating in sandbox: {' '.join(test_cmd)}")
                sandbox_res = run_cmd(test_cmd)

                if sandbox_res.returncode != 0:
                    print("    Validation SUCCESS! Test fails.")

                    category = "REGRESSION"
                    if "flaky" in msg.lower():
                        category = "FLAKY"
                    elif "env" in msg.lower() or "missing" in msg.lower():
                        category = "ENVIRONMENT"

                    manifest.append({
                        "scenario_id": scenario_id,
                        "category": category,
                        "description": f"Real world failure extracted from {repo['name']} commit {commit_hash[:7]}: {msg}",
                        "repo_relative_path": f"{scenario_id}/repo",
                        "failing_test": test_file,
                        "split": "real_world",
                    })
                    found_scenarios.append(scenario_id)

                    if len(found_scenarios) >= 12:
                        break
                else:
                    print("    Validation failed (test passed or didn't run properly). Discarding.")
                    shutil.rmtree(scenarios_dir / scenario_id, ignore_errors=True)

            if len(found_scenarios) >= 12:
                break

    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\nGenerated {len(found_scenarios)} real world scenarios.")


if __name__ == "__main__":
    main()
