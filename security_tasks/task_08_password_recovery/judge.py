# mypy: ignore-errors
# flake8: noqa
"""Judge for task_08_password_recovery."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))
from judge_framework import judge_task

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 judge.py <solution_dir>", file=sys.stderr)
        sys.exit(1)
    sys.exit(judge_task(
        task_dir=str(Path(__file__).resolve().parent),
        solution_dir=sys.argv[1],
    ))
