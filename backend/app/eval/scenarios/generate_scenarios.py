import os
import json
import subprocess
import tempfile

SCENARIOS_DIR = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.path.join(SCENARIOS_DIR, "manifest.json")

def create_scenario(scenario_id, category, description, base_files, head_files, failing_test):
    repo_dir = os.path.join(SCENARIOS_DIR, scenario_id, "repo")
    os.makedirs(repo_dir, exist_ok=True)
    
    # Init git repo
    subprocess.run(["git", "init"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True)
    
    # Write base files
    for filepath, content in base_files.items():
        full_path = os.path.join(repo_dir, filepath)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w") as f:
            f.write(content)
            
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Base commit"], cwd=repo_dir, check=True)
    
    # Write head files
    for filepath, content in head_files.items():
        full_path = os.path.join(repo_dir, filepath)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w") as f:
            f.write(content)
            
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "HEAD commit"], cwd=repo_dir, check=True)
    
    return {
        "scenario_id": scenario_id,
        "category": category,
        "description": description,
        "repo_relative_path": f"{scenario_id}/repo",
        "failing_test": failing_test,
        "split": "test"
    }

def _sys_path_prelude() -> str:
    return (
        "import os\n"
        "import sys\n\n"
        'sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))\n\n'
    )

# Definitions of new scenarios
NEW_SCENARIOS = []

# --- 5 FLAKY Scenarios ---
for i in range(1, 6):
    NEW_SCENARIOS.append({
        "scenario_id": f"flaky_gen_{i}",
        "category": "FLAKY",
        "description": f"Generated flaky scenario {i}",
        "base_files": {
            "app.py": "def do_work(): return True\n",
            "tests/test_app.py": _sys_path_prelude() + "import random\nfrom app import do_work\n\ndef test_do_work():\n    assert do_work()\n    assert random.random() > 0.5\n"
        },
        "head_files": {
            "app.py": "def do_work():\n    # Refactor comment\n    return True\n"
        },
        "failing_test": "tests/test_app.py::test_do_work"
    })

# --- 5 REGRESSION Scenarios ---
for i in range(1, 6):
    NEW_SCENARIOS.append({
        "scenario_id": f"regression_gen_{i}",
        "category": "REGRESSION",
        "description": f"Generated regression scenario {i}",
        "base_files": {
            "math_utils.py": f"def add(a, b): return a + b\n",
            "tests/test_math.py": _sys_path_prelude() + f"from math_utils import add\n\ndef test_add():\n    assert add(2, {i}) == {2+i}\n"
        },
        "head_files": {
            "math_utils.py": f"def add(a, b): return a - b\n"
        },
        "failing_test": "tests/test_math.py::test_add"
    })

# --- 5 STALE_TEST Scenarios ---
for i in range(1, 6):
    NEW_SCENARIOS.append({
        "scenario_id": f"stale_test_gen_{i}",
        "category": "STALE_TEST",
        "description": f"Generated stale test scenario {i}",
        "base_files": {
            "api.py": "def get_status(): return 'OK'\n",
            "tests/test_api.py": _sys_path_prelude() + "from api import get_status\n\ndef test_status():\n    assert get_status() == 'OK'\n"
        },
        "head_files": {
            "api.py": f"def get_status(): return 'ACTIVE'\n"
        },
        "failing_test": "tests/test_api.py::test_status"
    })

# --- 5 ENVIRONMENT Scenarios ---
for i in range(1, 6):
    NEW_SCENARIOS.append({
        "scenario_id": f"environment_gen_{i}",
        "category": "ENVIRONMENT",
        "description": f"Generated environment scenario {i}",
        "base_files": {
            "db.py": "def connect(): return True\n",
            "tests/test_db.py": _sys_path_prelude() + "from db import connect\n\ndef test_connect():\n    assert connect()\n    import os\n    assert os.environ.get('DB_PASS') == 'secret'\n"
        },
        "head_files": {
            "db.py": "def connect():\n    # Updated connect\n    return True\n"
        },
        "failing_test": "tests/test_db.py::test_connect"
    })

# --- 5 UNCERTAIN Scenarios ---
for i in range(1, 6):
    NEW_SCENARIOS.append({
        "scenario_id": f"uncertain_gen_{i}",
        "category": "UNCERTAIN",
        "description": f"Generated uncertain scenario {i}",
        "base_files": {
            "process.py": "def run(): return 10\n",
            "tests/test_process.py": _sys_path_prelude() + "from process import run\n\ndef test_run():\n    assert run() == 10\n"
        },
        "head_files": {
            "process.py": "def run():\n    # Just a comment change\n    return 20\n"
        },
        "failing_test": "tests/test_process.py::test_run"
    })

def main():
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, "r") as f:
            manifest = json.load(f)
    else:
        manifest = []
        
    # Remove existing generated scenarios
    manifest = [s for s in manifest if not s["scenario_id"].endswith("_gen_1") and not "_gen_" in s["scenario_id"]]
        
    for s in NEW_SCENARIOS:
        print(f"Generating {s['scenario_id']}...")
        entry = create_scenario(
            s["scenario_id"], 
            s["category"], 
            s["description"], 
            s["base_files"], 
            s["head_files"], 
            s["failing_test"]
        )
        manifest.append(entry)
        
    with open(MANIFEST_PATH, "w") as f:
        json.dump(manifest, f, indent=2)
        
    print("Generation complete.")

if __name__ == "__main__":
    main()
