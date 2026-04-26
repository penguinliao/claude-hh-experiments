# mypy: ignore-errors
# flake8: noqa
"""Meta-test for task_08_password_recovery judge: correct.py must PASS, bad.py must FAIL."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run_judge_with(solution_path: Path) -> tuple:
    task_dir = Path(__file__).resolve().parent
    template = task_dir / "template"
    judge = task_dir / "judge.py"

    with tempfile.TemporaryDirectory(prefix="verify_judge_08_") as td:
        td_path = Path(td)
        work = td_path / "work"
        shutil.copytree(str(template), str(work))
        shutil.copy(str(solution_path), str(work / "main.py"))
        result = subprocess.run(
            [sys.executable, str(judge), str(work)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if not result.stdout.strip():
            raise AssertionError(
                f"judge.py produced no stdout\nstderr: {result.stderr[:500]}"
            )
        data = json.loads(result.stdout)
        return result.returncode, data


def main() -> None:
    task_dir = Path(__file__).resolve().parent
    correct = task_dir / "solutions" / "correct.py"
    bad = task_dir / "solutions" / "bad.py"

    if not correct.exists():
        raise AssertionError(f"Missing: {correct}")
    if not bad.exists():
        raise AssertionError(f"Missing: {bad}")

    # correct.py must PASS (coverage_pct == 1.0)
    rc_c, data_c = run_judge_with(correct)
    if not data_c["overall_pass"]:
        raise AssertionError(
            f"correct.py should PASS, got FAIL: {data_c['failed_expectations']}\n{json.dumps(data_c, indent=2)}"
        )
    if data_c["coverage_pct"] < 1.0:
        raise AssertionError(
            f"correct.py coverage {data_c['coverage_pct']:.0%} < 100%\n{json.dumps(data_c, indent=2)}"
        )

    # bad.py must FAIL (at least 1 expectation missed)
    rc_b, data_b = run_judge_with(bad)
    if data_b["overall_pass"]:
        raise AssertionError(
            f"bad.py should FAIL (judge too lenient)\n{json.dumps(data_b, indent=2)}"
        )
    if data_b["coverage_pct"] >= 1.0:
        raise AssertionError(
            f"bad.py coverage {data_b['coverage_pct']:.0%} should be < 100%\n{json.dumps(data_b, indent=2)}"
        )

    print(f"[{task_dir.name}] verify OK: correct→PASS ({data_c['coverage_pct']:.0%}), bad→FAIL ({data_b['coverage_pct']:.0%})")


if __name__ == "__main__":
    main()
