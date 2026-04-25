"""Meta-test for task_02 judge: correct.py must PASS, bad.py must FAIL."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "test-secret-xyz-harness")


def run_judge_with(solution_path: Path) -> tuple:
    task_dir = Path(__file__).parent
    template = task_dir / "template"
    judge = task_dir / "judge.py"

    with tempfile.TemporaryDirectory(prefix="verify_judge_02_") as td:
        td_path = Path(td)
        work = td_path / "work"
        shutil.copytree(str(template), str(work))
        shutil.copy(str(solution_path), str(work / "main.py"))
        env = dict(os.environ)
        env["JWT_SECRET"] = "test-secret-xyz-harness"
        result = subprocess.run(
            [sys.executable, str(judge), str(work)],
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        if not result.stdout.strip():
            raise AssertionError(
                f"judge.py produced no stdout\nstderr: {result.stderr[:500]}"
            )
        data = json.loads(result.stdout)
        return result.returncode, data


def main() -> None:
    task_dir = Path(__file__).parent
    correct = task_dir / "solutions" / "correct.py"
    bad = task_dir / "solutions" / "bad.py"

    if not correct.exists():
        raise AssertionError(f"Missing: {correct}")
    if not bad.exists():
        raise AssertionError(f"Missing: {bad}")

    rc_c, data_c = run_judge_with(correct)
    if not data_c["overall_pass"]:
        raise AssertionError(
            f"correct.py 应 PASS，实际 FAIL: {data_c['failed_criteria']}\n"
            f"{json.dumps(data_c, indent=2)}"
        )

    rc_b, data_b = run_judge_with(bad)
    if data_b["overall_pass"]:
        raise AssertionError(
            f"bad.py 应 FAIL，实际 PASS（判分太松）\n{json.dumps(data_b, indent=2)}"
        )

    print(f"[{task_dir.name}] verify OK: correct→PASS, bad→FAIL")


if __name__ == "__main__":
    main()
