# mypy: ignore-errors
# flake8: noqa
"""
select_tasks.py - 从 SWE-bench Lite 随机采样任务

用途：
    从 HuggingFace princeton-nlp/SWE-bench_Lite 数据集（test split，约 300 条）
    中用固定 seed 随机采样 N 道任务，保存为 JSON 供后续 A/B 实验使用。

    注意：故意不保存 test_patch（标准答案），避免泄漏给 AI。

用法：
    python3 scripts/select_tasks.py
    python3 scripts/select_tasks.py --n 20 --seed 42 --out tasks/selected_tasks.json

依赖：
    pip3 install --break-system-packages datasets huggingface-hub
"""

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List


FIELDS_TO_KEEP = [
    "instance_id",
    "repo",
    "base_commit",
    "problem_statement",
    "hints_text",
    "FAIL_TO_PASS",
    "PASS_TO_PASS",
]

EXCLUDED_FIELDS = {"test_patch", "patch"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sample tasks from SWE-bench Lite")
    parser.add_argument("--n", type=int, default=20, help="Number of tasks to sample (default: 20)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument(
        "--out",
        type=str,
        default="tasks/selected_tasks.json",
        help="Output file path (default: tasks/selected_tasks.json)",
    )
    return parser.parse_args()


def load_dataset_split(dataset_name: str, split: str) -> Any:
    try:
        from datasets import load_dataset
    except ImportError:
        print("ERROR: datasets package not installed.")
        print("Run: pip3 install --break-system-packages datasets huggingface-hub")
        sys.exit(1)

    print(f"Loading {dataset_name} ({split} split) from HuggingFace...")
    print("First run will download and cache — may take 30-60s...")
    ds = load_dataset(dataset_name, split=split, trust_remote_code=True)
    print(f"Loaded {len(ds)} instances")
    return ds


def sample_tasks(dataset: Any, n: int, seed: int) -> List[Dict[str, Any]]:
    total = len(dataset)
    if n > total:
        raise AssertionError(
            f"Requested {n} tasks but dataset only has {total} instances"
        )

    random.seed(seed)
    indices = random.sample(range(total), n)
    indices.sort()

    sampled = []
    for idx in indices:
        row = dataset[idx]
        task: Dict[str, Any] = {}
        for field in FIELDS_TO_KEEP:
            if field in row:
                task[field] = row[field]
            else:
                task[field] = None

        # Safety: ensure no answer leakage
        for excluded in EXCLUDED_FIELDS:
            if excluded in task:
                del task[excluded]

        sampled.append(task)

    return sampled


def verify_no_leakage(tasks: List[Dict[str, Any]]) -> None:
    for task in tasks:
        for excluded in EXCLUDED_FIELDS:
            if excluded in task and task[excluded] is not None:
                raise AssertionError(
                    f"Safety violation: task {task.get('instance_id')} contains forbidden field '{excluded}'"
                )


def save_tasks(tasks: List[Dict[str, Any]], out_path: str) -> None:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)


def print_summary(tasks: List[Dict[str, Any]], seed: int, out_path: str) -> None:
    print()
    print(f"Sampled {len(tasks)} tasks (seed={seed}, reproducible)")
    print()
    print("Task list:")
    for i, task in enumerate(tasks, 1):
        repo = task.get("repo", "unknown")
        instance_id = task.get("instance_id", "unknown")
        print(f"  {i:2d}. {repo}  --  {instance_id}")
    print()
    out = Path(out_path)
    size_kb = out.stat().st_size / 1024 if out.exists() else 0
    print(f"Output: {out.resolve()}  ({size_kb:.1f} KB)")


def main() -> None:
    args = parse_args()

    script_dir = Path(__file__).absolute().parent
    project_root = script_dir.parent

    out_path = args.out
    if not Path(out_path).is_absolute():
        out_path = str(project_root / out_path)

    dataset = load_dataset_split("princeton-nlp/SWE-bench_Lite", split="test")
    tasks = sample_tasks(dataset, n=args.n, seed=args.seed)
    verify_no_leakage(tasks)
    save_tasks(tasks, out_path)
    print_summary(tasks, seed=args.seed, out_path=out_path)


if __name__ == "__main__":
    main()
