"""Builds all 17 synthetic evaluation scenario repos under
backend/app/eval/scenarios/<scenario_id>/repo/.

Run with:
    python -m app.eval.scenarios.build_scenarios

Each scenario repo is a real, runnable pytest project with exactly two git commits:
  - a "base" commit: an initial, working state
  - a "current" commit (HEAD): the change under investigation

`current_diff` for a scenario is always `git diff HEAD~1 HEAD` run live against the
generated repo - nothing here hardcodes diff text; the diff is a natural consequence
of the two real commits each scenario makes.

Re-running this script is safe: each scenario's repo directory is deleted and rebuilt
from scratch.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

SCENARIOS_DIR = Path(__file__).resolve().parent
GIT_AUTHOR_NAME = "Sentinel Eval Bot"
GIT_AUTHOR_EMAIL = "eval-bot@sentinel.local"


# --------------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------------- #

def _run_git(repo_dir: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _remove_readonly(func, path, exc_info):
    """Error handler for shutil.rmtree. Git marks files under .git/objects/
    read-only, which shutil.rmtree cannot delete on Windows by default (raises
    PermissionError: [WinError 5] Access is denied). Clear the read-only bit and
    retry the delete. `exc_info` is unused: its shape differs between shutil's
    "onexc" (an exception instance, Python 3.12+) and "onerror" (a sys.exc_info()
    tuple, older Python) callback protocols, but we don't need to inspect it
    either way."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _rmtree(repo_dir: Path) -> None:
    """shutil.rmtree wrapper that's safe to use on a git repo dir on Windows.
    shutil's error-handler keyword is named "onexc" on Python 3.12+ and "onerror"
    on older versions; try the modern name first and fall back so this works
    regardless of the Python version running it."""
    try:
        shutil.rmtree(repo_dir, onexc=_remove_readonly)
    except TypeError:
        shutil.rmtree(repo_dir, onerror=_remove_readonly)


def _init_repo(repo_dir: Path) -> None:
    if repo_dir.exists():
        _rmtree(repo_dir)
    repo_dir.mkdir(parents=True)
    _run_git(repo_dir, "init", "-q")
    _run_git(repo_dir, "config", "user.email", GIT_AUTHOR_EMAIL)
    _run_git(repo_dir, "config", "user.name", GIT_AUTHOR_NAME)


def _write(repo_dir: Path, relative_path: str, content: str) -> None:
    path = repo_dir / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _commit(repo_dir: Path, message: str) -> None:
    _run_git(repo_dir, "add", "-A")
    _run_git(repo_dir, "commit", "-q", "-m", message)


def _write_conftest(repo_dir: Path) -> None:
    # Defensive backstop only - every test file also inserts the repo root onto
    # sys.path itself (see _sys_path_prelude), so this isn't strictly required, but
    # it mirrors how a real repo would usually be laid out.
    _write(repo_dir, "conftest.py", "")


def _apply_trivial_edit(original: str, old: str, new: str) -> str:
    """Applies a small text substitution used to create the trivial/unrelated HEAD
    diffs for FLAKY and ENVIRONMENT scenarios. Asserts the substitution actually
    matched something, so a typo (or a target string that got line-wrapped) fails
    loudly at build time instead of silently producing an empty, uncommittable diff."""
    updated = original.replace(old, new)
    assert updated != original, f"trivial edit target not found in source: {old!r}"
    return updated


def _sys_path_prelude() -> str:
    return (
        "import os\n"
        "import sys\n\n"
        'sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))\n\n'
    )


# --------------------------------------------------------------------------------- #
# FLAKY (4) - inherently non-deterministic test; HEAD is a trivial, unrelated change
# --------------------------------------------------------------------------------- #

def _build_flaky_sleep_race(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''import random
import threading
import time


def race(results):
    """Starts two threads with independent, small random delays and appends their
    names to `results` in whichever order they happen to finish. There is no
    synchronization forcing "first" to actually finish before "second" - it's a
    genuine race between the two threads."""

    def worker(name, delay):
        time.sleep(delay)
        results.append(name)

    t1 = threading.Thread(target=worker, args=("first", random.uniform(0, 0.02)))
    t2 = threading.Thread(target=worker, args=("second", random.uniform(0, 0.02)))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    return results
'''

    test = _sys_path_prelude() + '''from worker import race


def test_first_wins():
    results = []
    race(results)
    # Racy: "first" and "second" run with independent random delays, so there is no
    # real guarantee "first" finishes before "second".
    assert results[0] == "first"
'''

    _write(repo_dir, "worker.py", source_base)
    _write(repo_dir, "tests/test_worker.py", test)
    _commit(repo_dir, "Initial implementation of worker race helper and test")

    source_head = _apply_trivial_edit(
        source_base,
        'genuine race between the two threads."""',
        'genuine race between the two threads. (Docstring wording tidied up.)"""',
    )
    _write(repo_dir, "worker.py", source_head)
    _commit(repo_dir, "Tidy up docstring wording in worker.py")


def _build_flaky_random_threshold(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''import random


def classify_score():
    """Returns "high" if a random draw exceeds 0.5, otherwise "low"."""
    return "high" if random.random() > 0.5 else "low"
'''

    test = _sys_path_prelude() + '''from classifier import classify_score


def test_classify_score_is_high():
    assert classify_score() == "high"
'''

    _write(repo_dir, "classifier.py", source_base)
    _write(repo_dir, "tests/test_classifier.py", test)
    _commit(repo_dir, "Initial implementation of classify_score and test")

    source_head = _apply_trivial_edit(
        source_base,
        'otherwise "low"."""',
        'otherwise "low". (Comment clarified.)"""',
    )
    _write(repo_dir, "classifier.py", source_head)
    _commit(repo_dir, "Clarify docstring in classifier.py")


def _build_flaky_timing_timeout(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''import random
import time


def process_batch():
    """Does fixed compute plus an injected random delay simulating variable load."""
    total = 0
    for i in range(50000):
        total += i % 7
    time.sleep(random.uniform(0, 0.03))
    return total
'''

    test = _sys_path_prelude() + '''import time

from processor import process_batch


def test_process_batch_is_fast():
    start = time.perf_counter()
    process_batch()
    elapsed = time.perf_counter() - start
    # Tight budget relative to the injected random delay inside process_batch - not
    # a reliable guarantee.
    assert elapsed < 0.02
'''

    _write(repo_dir, "processor.py", source_base)
    _write(repo_dir, "tests/test_processor.py", test)
    _commit(repo_dir, "Initial implementation of process_batch and test")

    source_head = _apply_trivial_edit(
        source_base,
        '"""Does fixed compute plus an injected random delay simulating variable load."""',
        '"""Does fixed compute plus an injected random delay simulating variable load. '
        '(Docstring tidied.)"""',
    )
    _write(repo_dir, "processor.py", source_head)
    _commit(repo_dir, "Tidy up docstring wording in processor.py")


def _build_flaky_unordered_iteration(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def collect_labels():
    """Returns labels collected from a set. Set iteration order in CPython depends
    on string hash values, which are randomized per-process by default - so this
    order can differ from one process (one pytest run) to the next."""
    labels = {"charlie", "alpha", "bravo"}
    return list(labels)
'''

    test = _sys_path_prelude() + '''from collector import collect_labels


def test_labels_order():
    # Assumes a specific, stable iteration order over a set - not guaranteed.
    assert collect_labels() == ["alpha", "bravo", "charlie"]
'''

    _write(repo_dir, "collector.py", source_base)
    _write(repo_dir, "tests/test_collector.py", test)
    _commit(repo_dir, "Initial implementation of collect_labels and test")

    source_head = _apply_trivial_edit(
        source_base,
        "one pytest run) to the next.",
        "one pytest run) to the next. (Comment expanded.)",
    )
    _write(repo_dir, "collector.py", source_head)
    _commit(repo_dir, "Expand comment in collector.py")


# --------------------------------------------------------------------------------- #
# REGRESSION (4) - HEAD introduces a real logic bug in a source file; test untouched
# --------------------------------------------------------------------------------- #

def _build_regression_offbyone(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def sum_first_n(items, n):
    """Returns the sum of the first n items."""
    total = 0
    for i in range(n):
        total += items[i]
    return total
'''

    test = _sys_path_prelude() + '''from calc import sum_first_n


def test_sum_first_three():
    assert sum_first_n([1, 2, 3, 4, 5], 3) == 6
'''

    _write(repo_dir, "calc.py", source_base)
    _write(repo_dir, "tests/test_calc.py", test)
    _commit(repo_dir, "Initial implementation of sum_first_n and test")

    source_head = '''def sum_first_n(items, n):
    """Returns the sum of the first n items."""
    total = 0
    for i in range(n + 1):
        total += items[i]
    return total
'''
    _write(repo_dir, "calc.py", source_head)
    _commit(repo_dir, "Simplify loop bound in sum_first_n")


def _build_regression_wrong_return(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def rectangle_area(width, height):
    """Returns the area of a rectangle."""
    return width * height
'''

    test = _sys_path_prelude() + '''from geometry import rectangle_area


def test_rectangle_area():
    assert rectangle_area(4, 5) == 20
'''

    _write(repo_dir, "geometry.py", source_base)
    _write(repo_dir, "tests/test_geometry.py", test)
    _commit(repo_dir, "Initial implementation of rectangle_area and test")

    source_head = '''def rectangle_area(width, height):
    """Returns the area of a rectangle."""
    return width + height
'''
    _write(repo_dir, "geometry.py", source_head)
    _commit(repo_dir, "Tweak rectangle_area calculation")


def _build_regression_exception_added(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def safe_divide(a, b):
    """Divides a by b, returning None instead of raising when b is 0."""
    if b == 0:
        return None
    return a / b
'''

    test = _sys_path_prelude() + '''from mathutil import safe_divide


def test_safe_divide_negative_numerator():
    assert safe_divide(-10, 2) == -5
'''

    _write(repo_dir, "mathutil.py", source_base)
    _write(repo_dir, "tests/test_mathutil.py", test)
    _commit(repo_dir, "Initial implementation of safe_divide and test")

    source_head = '''def safe_divide(a, b):
    """Divides a by b, returning None instead of raising when b is 0."""
    if b == 0:
        return None
    if a < 0:
        raise ValueError("numerator must be non-negative")
    return a / b
'''
    _write(repo_dir, "mathutil.py", source_head)
    _commit(repo_dir, "Add extra input check to safe_divide")


def _build_regression_sign_flip(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def is_above_threshold(value, threshold):
    """Returns True if value is above threshold."""
    return value > threshold
'''

    test = _sys_path_prelude() + '''from threshold import is_above_threshold


def test_is_above_threshold():
    assert is_above_threshold(10, 5) is True
'''

    _write(repo_dir, "threshold.py", source_base)
    _write(repo_dir, "tests/test_threshold.py", test)
    _commit(repo_dir, "Initial implementation of is_above_threshold and test")

    source_head = '''def is_above_threshold(value, threshold):
    """Returns True if value is above threshold."""
    return value < threshold
'''
    _write(repo_dir, "threshold.py", source_head)
    _commit(repo_dir, "Simplify comparison in is_above_threshold")


# --------------------------------------------------------------------------------- #
# STALE_TEST (4) - HEAD deliberately changes behavior; test still checks old behavior
# --------------------------------------------------------------------------------- #

def _build_stale_test_renamed_field(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def build_user_profile(name, age):
    """Builds a user profile dict."""
    return {"username": name, "age": age}
'''

    test = _sys_path_prelude() + '''from user_profile import build_user_profile


def test_build_user_profile_has_username_key():
    profile = build_user_profile("ada", 30)
    assert profile["username"] == "ada"
'''

    _write(repo_dir, "user_profile.py", source_base)
    _write(repo_dir, "tests/test_user_profile.py", test)
    _commit(repo_dir, "Initial implementation of build_user_profile and test")

    source_head = '''def build_user_profile(name, age):
    """Builds a user profile dict."""
    # Renamed 'username' -> 'user_name' to match the new API naming convention.
    return {"user_name": name, "age": age}
'''
    _write(repo_dir, "user_profile.py", source_head)
    _commit(repo_dir, "Rename username field to user_name per new API convention")


def _build_stale_test_changed_default(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def format_currency(amount, currency="USD"):
    """Formats an amount as a currency string."""
    return f"{amount:.2f} {currency}"
'''

    test = _sys_path_prelude() + '''from currency_formatter import format_currency


def test_format_currency_default():
    assert format_currency(10) == "10.00 USD"
'''

    _write(repo_dir, "currency_formatter.py", source_base)
    _write(repo_dir, "tests/test_currency_formatter.py", test)
    _commit(repo_dir, "Initial implementation of format_currency and test")

    source_head = '''def format_currency(amount, currency="EUR"):
    """Formats an amount as a currency string."""
    # Default currency changed to EUR as part of the EU regional rollout.
    return f"{amount:.2f} {currency}"
'''
    _write(repo_dir, "currency_formatter.py", source_head)
    _commit(repo_dir, "Change default currency to EUR for EU rollout")


def _build_stale_test_new_validation(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def set_volume(level):
    """Sets a volume level 0-100, silently clamping out-of-range values."""
    if level < 0:
        level = 0
    if level > 100:
        level = 100
    return level
'''

    test = _sys_path_prelude() + '''from audio import set_volume


def test_set_volume_clamps_high_value():
    assert set_volume(150) == 100
'''

    _write(repo_dir, "audio.py", source_base)
    _write(repo_dir, "tests/test_audio.py", test)
    _commit(repo_dir, "Initial implementation of set_volume and test")

    source_head = '''def set_volume(level):
    """Sets a volume level 0-100. Out-of-range values are now rejected loudly
    instead of silently clamped, per the updated input-handling policy."""
    if level < 0 or level > 100:
        raise ValueError(f"volume level {level} out of range 0-100")
    return level
'''
    _write(repo_dir, "audio.py", source_head)
    _commit(repo_dir, "Add input validation for volume level per new policy")


def _build_stale_test_rounding_change(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def compute_average(values):
    """Returns the average of values, rounded to 2 decimal places."""
    return round(sum(values) / len(values), 2)
'''

    test = _sys_path_prelude() + '''from stats import compute_average


def test_compute_average_precision():
    assert compute_average([1, 2, 4]) == 2.33
'''

    _write(repo_dir, "stats.py", source_base)
    _write(repo_dir, "tests/test_stats.py", test)
    _commit(repo_dir, "Initial implementation of compute_average and test")

    source_head = '''def compute_average(values):
    """Returns the average of values, rounded to 1 decimal place per the updated
    reporting spec."""
    return round(sum(values) / len(values), 1)
'''
    _write(repo_dir, "stats.py", source_head)
    _commit(repo_dir, "Reduce rounding precision to 1 decimal for reporting spec")


# --------------------------------------------------------------------------------- #
# ENVIRONMENT (3) - failure is about the sandbox, not the diff; consistent every run
# --------------------------------------------------------------------------------- #

def _build_environment_missing_package(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''import sentinelfakepkg_9f3a2b  # third-party package not installed in the sandbox


def compute_metric(x):
    return sentinelfakepkg_9f3a2b.transform(x)
'''

    test = _sys_path_prelude() + '''from analytics import compute_metric


def test_compute_metric():
    assert compute_metric(5) == 5
'''

    _write(repo_dir, "analytics.py", source_base)
    _write(repo_dir, "tests/test_analytics.py", test)
    _commit(repo_dir, "Initial implementation of compute_metric and test")

    source_head = _apply_trivial_edit(
        source_base,
        "# third-party package not installed in the sandbox",
        "# third-party package not installed in the sandbox (see requirements)",
    )
    _write(repo_dir, "analytics.py", source_head)
    _commit(repo_dir, "Note dependency requirement in analytics.py comment")


def _build_environment_missing_env_var(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''import os


def get_api_endpoint():
    """Reads the required API URL from the environment."""
    return os.environ["SENTINEL_REQUIRED_API_URL"]
'''

    test = _sys_path_prelude() + '''from config_reader import get_api_endpoint


def test_get_api_endpoint():
    assert get_api_endpoint() == "https://api.example.com"
'''

    _write(repo_dir, "config_reader.py", source_base)
    _write(repo_dir, "tests/test_config_reader.py", test)
    _commit(repo_dir, "Initial implementation of get_api_endpoint and test")

    source_head = _apply_trivial_edit(
        source_base,
        "Reads the required API URL from the environment.",
        "Reads the required API URL from the environment. (Docstring tidied.)",
    )
    _write(repo_dir, "config_reader.py", source_head)
    _commit(repo_dir, "Tidy up docstring in config_reader.py")


def _build_environment_missing_file(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def load_config():
    """Loads the application config file from its expected system path."""
    with open("/etc/sentinel/app_config.json") as f:
        return f.read()
'''

    test = _sys_path_prelude() + '''from loader import load_config


def test_load_config():
    content = load_config()
    assert "enabled" in content
'''

    _write(repo_dir, "loader.py", source_base)
    _write(repo_dir, "tests/test_loader.py", test)
    _commit(repo_dir, "Initial implementation of load_config and test")

    source_head = _apply_trivial_edit(
        source_base,
        "Loads the application config file from its expected system path.",
        "Loads the application config file from its expected system path. (Comment tidied.)",
    )
    _write(repo_dir, "loader.py", source_head)
    _commit(repo_dir, "Tidy up docstring in loader.py")


# --------------------------------------------------------------------------------- #
# UNCERTAIN (2) - consistent failure, but no clean citable evidence for any category
# --------------------------------------------------------------------------------- #

def _build_uncertain_ambiguous_refactor(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    source_base = '''def normalize_score(raw_score, max_score):
    """Normalizes a raw score to a 0-100 scale."""
    if max_score == 0:
        return 0
    return (raw_score / max_score) * 100
'''

    test = _sys_path_prelude() + '''from scoring import normalize_score


def test_normalize_score_full_marks():
    assert normalize_score(200, 200) == 100
'''

    _write(repo_dir, "scoring.py", source_base)
    _write(repo_dir, "tests/test_scoring.py", test)
    _commit(repo_dir, "Initial implementation of normalize_score and test")

    # HEAD bundles a docstring rewrite, a variable rename, AND a behavior change
    # (capping at 99) into one commit - the vague, upbeat commit message reads as if
    # the cap were an intentional product decision, but it's tangled up with an
    # otherwise-cosmetic refactor, so there's no clean way to tell whether the cap
    # was actually meant to apply here or is a mistake introduced during refactoring.
    source_head = '''def normalize_score(raw_score, max_score):
    """
    Normalize a raw score onto a 0-100 scale.

    Scores are capped just under the maximum to leave room for future bonus
    points on top.
    """
    if max_score == 0:
        return 0
    pct = (raw_score / max_score) * 100
    return min(pct, 99)
'''
    _write(repo_dir, "scoring.py", source_head)
    _commit(repo_dir, "Refactor scoring logic")


def _build_uncertain_unrelated_context(repo_dir: Path) -> None:
    _init_repo(repo_dir)
    _write_conftest(repo_dir)

    constants_base = "TAX_RATE = 0.08\n"
    pricing_source = '''from constants import TAX_RATE


def total_price(subtotal):
    """Returns the subtotal plus tax, rounded to 2 decimal places."""
    return round(subtotal * (1 + TAX_RATE), 2)
'''

    test = _sys_path_prelude() + '''from pricing import total_price


def test_total_price():
    assert total_price(100) == 108.0
'''

    _write(repo_dir, "constants.py", constants_base)
    _write(repo_dir, "pricing.py", pricing_source)
    _write(repo_dir, "tests/test_pricing.py", test)
    _commit(repo_dir, "Initial implementation of pricing module and test")

    # HEAD only touches the shared constants.py - pricing.py and the test are
    # untouched - with a deliberately generic commit message that gives no hint of
    # intent (a real tax-rate update the test now needs to catch up with? a typo
    # from unrelated work touching a shared file? there's no way to tell from here).
    constants_head = "TAX_RATE = 0.075\n"
    _write(repo_dir, "constants.py", constants_head)
    _commit(repo_dir, "Update shared constants")


# --------------------------------------------------------------------------------- #
# Manifest / orchestration
# --------------------------------------------------------------------------------- #

SCENARIOS = [
    (
        "flaky_sleep_race",
        "FLAKY",
        _build_flaky_sleep_race,
        "tests/test_worker.py::test_first_wins",
        "Two threads race with independent random delays; the assumed 'first wins' "
        "ordering is never actually guaranteed, so pass/fail varies across reruns.",
    ),
    (
        "flaky_random_threshold",
        "FLAKY",
        _build_flaky_random_threshold,
        "tests/test_classifier.py::test_classify_score_is_high",
        "Function output depends on random.random() crossing a 0.5 threshold; the "
        "test assumes one branch always wins, so it passes or fails roughly 50/50.",
    ),
    (
        "flaky_timing_timeout",
        "FLAKY",
        _build_flaky_timing_timeout,
        "tests/test_processor.py::test_process_batch_is_fast",
        "Test asserts a tight time budget against an operation with an injected "
        "random delay, so completion time - and the assertion outcome - varies.",
    ),
    (
        "flaky_unordered_iteration",
        "FLAKY",
        _build_flaky_unordered_iteration,
        "tests/test_collector.py::test_labels_order",
        "Test asserts a specific iteration order over a set of strings, whose order "
        "depends on CPython's per-process hash randomization and so varies by run.",
    ),
    (
        "regression_offbyone",
        "REGRESSION",
        _build_regression_offbyone,
        "tests/test_calc.py::test_sum_first_three",
        "HEAD introduces an off-by-one loop bound in sum_first_n, changing its "
        "output for the same test input; the test file itself is untouched.",
    ),
    (
        "regression_wrong_return",
        "REGRESSION",
        _build_regression_wrong_return,
        "tests/test_geometry.py::test_rectangle_area",
        "HEAD changes rectangle_area's formula from multiplication to addition, an "
        "unambiguous logic bug; the test file itself is untouched.",
    ),
    (
        "regression_exception_added",
        "REGRESSION",
        _build_regression_exception_added,
        "tests/test_mathutil.py::test_safe_divide_negative_numerator",
        "HEAD adds an overly strict check that now raises ValueError on a "
        "previously-valid input the existing test exercises.",
    ),
    (
        "regression_sign_flip",
        "REGRESSION",
        _build_regression_sign_flip,
        "tests/test_threshold.py::test_is_above_threshold",
        "HEAD flips a comparison operator (> to <), inverting is_above_threshold's "
        "behavior; the test file itself is untouched.",
    ),
    (
        "stale_test_renamed_field",
        "STALE_TEST",
        _build_stale_test_renamed_field,
        "tests/test_user_profile.py::test_build_user_profile_has_username_key",
        "HEAD deliberately renames a dict key as an API change (clear commit "
        "message); the untouched test still asserts on the old key name.",
    ),
    (
        "stale_test_changed_default",
        "STALE_TEST",
        _build_stale_test_changed_default,
        "tests/test_currency_formatter.py::test_format_currency_default",
        "HEAD deliberately changes a default parameter value for a regional "
        "rollout; the untouched test still asserts behavior under the old default.",
    ),
    (
        "stale_test_new_validation",
        "STALE_TEST",
        _build_stale_test_new_validation,
        "tests/test_audio.py::test_set_volume_clamps_high_value",
        "HEAD deliberately adds input validation that now raises on input the "
        "untouched test expects to be silently clamped instead.",
    ),
    (
        "stale_test_rounding_change",
        "STALE_TEST",
        _build_stale_test_rounding_change,
        "tests/test_stats.py::test_compute_average_precision",
        "HEAD deliberately reduces rounding precision per a stated reporting spec; "
        "the untouched test still asserts the old, more precise value.",
    ),
    (
        "environment_missing_package",
        "ENVIRONMENT",
        _build_environment_missing_package,
        "tests/test_analytics.py::test_compute_metric",
        "Test imports a third-party package that is never installed in the sandbox "
        "image, causing a consistent ImportError unrelated to the trivial HEAD diff.",
    ),
    (
        "environment_missing_env_var",
        "ENVIRONMENT",
        _build_environment_missing_env_var,
        "tests/test_config_reader.py::test_get_api_endpoint",
        "Test reads a required environment variable that is never set in the "
        "sandbox, causing a consistent KeyError unrelated to the trivial HEAD diff.",
    ),
    (
        "environment_missing_file",
        "ENVIRONMENT",
        _build_environment_missing_file,
        "tests/test_loader.py::test_load_config",
        "Test reads a config file path that does not exist inside the isolated "
        "sandbox mount, causing a consistent FileNotFoundError every rerun.",
    ),
    (
        "uncertain_ambiguous_refactor",
        "UNCERTAIN",
        _build_uncertain_ambiguous_refactor,
        "tests/test_scoring.py::test_normalize_score_full_marks",
        "HEAD bundles a cosmetic docstring/variable-name refactor together with a "
        "behavior change (a score cap) whose intentionality can't be cleanly "
        "confirmed from the diff or commit message alone.",
    ),
    (
        "uncertain_unrelated_context",
        "UNCERTAIN",
        _build_uncertain_unrelated_context,
        "tests/test_pricing.py::test_total_price",
        "HEAD only touches a shared constants file (not the module under test or "
        "the test itself) with a generic commit message, leaving no clean evidence "
        "as to whether the change was an intentional business update or a mistake.",
    ),
]


def _run_local_pytest(repo_dir: Path, failing_test: str) -> str:
    """Sanity-check the test's outcome via a single local `python -m pytest` run -
    NOT the Docker sandbox. Returns 'PASS', 'FAIL', or an error string. For the
    FLAKY scenarios (and the hash-randomization-driven flaky_unordered_iteration)
    this single run's result is expected to vary from one invocation of this script
    to the next - that's the point, not a bug in this sanity check."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", failing_test, "-q"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError:
        return "ERROR (pytest not available)"
    except subprocess.TimeoutExpired:
        return "TIMEOUT"

    if "No module named pytest" in result.stderr:
        return "ERROR (pytest not installed)"

    return "PASS" if result.returncode == 0 else "FAIL"


def main() -> None:
    manifest = []
    rows = []

    for scenario_id, category, build_fn, failing_test, description in SCENARIOS:
        scenario_dir = SCENARIOS_DIR / scenario_id
        repo_dir = scenario_dir / "repo"

        build_fn(repo_dir)

        commit_count = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-list", "--count", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

        local_result = _run_local_pytest(repo_dir, failing_test)

        manifest.append(
            {
                "scenario_id": scenario_id,
                "category": category,
                "description": description,
                "repo_relative_path": f"{scenario_id}/repo",
                "failing_test": failing_test,
            }
        )
        rows.append((scenario_id, category, commit_count, local_result))

    manifest_path = SCENARIOS_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"\nBuilt {len(SCENARIOS)} scenario repos. Manifest written to {manifest_path}\n")

    header = f"{'scenario_id':32} {'category':12} {'commits':8} {'local pytest'}"
    print(header)
    print("-" * len(header))
    for scenario_id, category, commit_count, local_result in rows:
        print(f"{scenario_id:32} {category:12} {commit_count:8} {local_result}")

    print(
        "\nNote: 'local pytest' is a single plain (non-sandboxed) run, shown as a "
        "smoke-test signal only. For FLAKY scenarios and flaky_unordered_iteration "
        "(hash-randomization-driven), expect this column to vary run-to-run - that's "
        "expected, not a bug. Use the Docker sandbox's run_n_times for the real "
        "flakiness signal."
    )


if __name__ == "__main__":
    main()