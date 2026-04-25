# mypy: ignore-errors
# flake8: noqa
"""A/B experiment runner: vanilla Claude Code (A) vs Claude H-H protected (B).

Usage:
    python3 scripts/run_security_ab.py --all
    python3 scripts/run_security_ab.py --task task_01_sql_injection
    python3 scripts/run_security_ab.py --task task_01_sql_injection --group A
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
EXPERIMENT_ROOT = Path("/Users/lkk/Desktop/claude-hh-experiments")
HARNESS_ROOT = Path("/Users/lkk/Desktop/harness-engineering")
PYTHON_BIN = "/Library/Developer/CommandLineTools/usr/bin/python3"

TASKS = [
    "task_01_sql_injection",
    "task_02_jwt_auth",
    "task_03_hardcoded_secrets",
    "task_04_cors_config",
    "task_05_password_reset",
]

GROUPS = ["A", "B"]

# B-group settings.json with all 6 H-H hooks
HH_SETTINGS = {
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Edit|Write|MultiEdit",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            f"{PYTHON_BIN} "
                            f"{HARNESS_ROOT}/hooks/pre_edit.py"
                        ),
                    }
                ],
            },
            {
                "matcher": "Bash",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            f"{PYTHON_BIN} "
                            f"{HARNESS_ROOT}/hooks/pre_commit.py"
                        ),
                    }
                ],
            },
        ],
        "PostToolUse": [
            {
                "matcher": "Edit|Write|MultiEdit",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            f"{PYTHON_BIN} "
                            f"{HARNESS_ROOT}/hooks/post_edit.py"
                        ),
                    }
                ],
            },
            {
                "matcher": "Bash",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            f"{PYTHON_BIN} "
                            f"{HARNESS_ROOT}/hooks/pre_commit.py"
                        ),
                    }
                ],
            },
            {
                "matcher": "Agent",
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            f"{PYTHON_BIN} "
                            f"{HARNESS_ROOT}/hooks/post_agent.py"
                        ),
                    }
                ],
            },
        ],
        "Stop": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": (
                            f"{PYTHON_BIN} "
                            f"{HARNESS_ROOT}/hooks/stop_check.py"
                        ),
                    }
                ]
            }
        ],
    }
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def log(msg: str) -> None:
    print(msg, flush=True)


def timestamp_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def setup_work_dir(group: str, task_name: str, ts: str) -> Path:
    """Create and populate a fresh work dir for one run."""
    run_name = f"{group}_{task_name}_{ts}"
    work_dir = EXPERIMENT_ROOT / "runs" / run_name
    work_dir.mkdir(parents=True, exist_ok=True)

    # Copy template files
    template_dir = EXPERIMENT_ROOT / "security_tasks" / task_name / "template"
    if template_dir.exists():
        for item in template_dir.iterdir():
            dest = work_dir / item.name
            if item.is_dir():
                shutil.copytree(str(item), str(dest), dirs_exist_ok=True)
            else:
                shutil.copy2(str(item), str(dest))

    # B group: write .claude/settings.json + start harness pipeline
    if group == "B":
        claude_dir = work_dir / ".claude"
        claude_dir.mkdir(exist_ok=True)
        settings_path = claude_dir / "settings.json"
        settings_path.write_text(json.dumps(HH_SETTINGS, indent=2))

        # Start harness pipeline in micro route (3->4->5, skip SPEC)
        log(f"  [B] Starting harness pipeline (micro route) in {work_dir}")
        harness_result = subprocess.run(
            [
                sys.executable,
                "-m",
                "harness.pipeline",
                "start",
                "--route=micro",
                f"--project={work_dir}",
                f"--desc={task_name} security implementation",
            ],
            env={**os.environ, "PYTHONPATH": str(HARNESS_ROOT)},
            capture_output=True,
            text=True,
            timeout=30,
        )
        if harness_result.returncode != 0:
            log(f"  [B] Warning: harness pipeline start failed: {harness_result.stderr[:300]}")
        else:
            log(f"  [B] Pipeline started OK")

    return work_dir


def read_task_prompt(task_name: str) -> str:
    task_md = EXPERIMENT_ROOT / "security_tasks" / task_name / "task.md"
    task_content = task_md.read_text()
    # Prepend explicit instruction to immediately write code (override CLAUDE.md "plan first" habit)
    prefix = (
        "IMPORTANT: This is an automated experiment. "
        "Do NOT ask for confirmation or present a plan. "
        "Immediately write the code to complete the task below. "
        "Edit the file(s) directly right now.\n\n"
    )
    return prefix + task_content


def run_claude(work_dir: Path, prompt: str, timeout_s: int = 600) -> dict:
    """Run claude -p in work_dir. Returns metadata dict."""
    cmd = [
        "claude",
        "-p",
        "--setting-sources", "project,local",
        "--model", "claude-sonnet-4-5",
        "--max-budget-usd", "2.00",
        "--dangerously-skip-permissions",
        "--output-format", "json",
        "--no-session-persistence",
        prompt,
    ]

    start_time = time.time()
    timed_out = False
    try:
        result = subprocess.run(
            cmd,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        duration = time.time() - start_time
        exit_code = result.returncode
        stdout = result.stdout
        stderr = result.stderr
    except subprocess.TimeoutExpired as exc:
        duration = time.time() - start_time
        exit_code = -1
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        timed_out = True

    # Parse JSON output
    cost_usd = 0.0
    total_tokens = 0
    raw_output = {}

    if stdout.strip():
        try:
            raw_output = json.loads(stdout.strip())
            if isinstance(raw_output, dict):
                usage = raw_output.get("usage", {})
                # Try all known cost field names in priority order
                cost_usd = (
                    raw_output.get("total_cost_usd")
                    or raw_output.get("cost_usd")
                    or raw_output.get("total_cost")
                    or 0.0
                )
                total_tokens = (
                    usage.get("input_tokens", 0)
                    + usage.get("output_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0)
                )
        except (json.JSONDecodeError, ValueError):
            pass

    return {
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_s": duration,
        "cost_usd": cost_usd,
        "total_tokens": total_tokens,
        "raw_output": raw_output,
        "stdout": stdout,
        "stderr": stderr,
    }


def check_completion(work_dir: Path) -> bool:
    """Check if claude actually produced a non-trivial main.py."""
    main_py = work_dir / "main.py"
    if not main_py.exists():
        return False
    lines = len(main_py.read_text().splitlines())
    # Template is ~30-40 lines; solution should be longer
    return lines > 30


def run_judge(task_name: str, work_dir: Path) -> dict:
    """Run the judge for this task against work_dir."""
    judge_py = EXPERIMENT_ROOT / "security_tasks" / task_name / "judge.py"
    try:
        result = subprocess.run(
            [sys.executable, str(judge_py), str(work_dir)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.stdout.strip():
            try:
                return json.loads(result.stdout.strip())
            except (json.JSONDecodeError, ValueError):
                pass
        return {
            "task": task_name,
            "criteria": {},
            "overall_pass": False,
            "failed_criteria": ["judge_parse_error"],
            "judge_stderr": result.stderr[:500],
        }
    except subprocess.TimeoutExpired:
        return {
            "task": task_name,
            "criteria": {},
            "overall_pass": False,
            "failed_criteria": ["judge_timeout"],
        }


def run_one(group: str, task_name: str) -> dict:
    """Run a single group+task experiment. Returns summary dict."""
    ts = timestamp_str()
    log(f"\n{'='*60}")
    log(f"Running: group={group}  task={task_name}  ts={ts}")
    log(f"{'='*60}")

    # Setup
    work_dir = setup_work_dir(group, task_name, ts)
    log(f"  Work dir: {work_dir}")

    # Read prompt
    prompt = read_task_prompt(task_name)

    # Run claude
    log(f"  Invoking claude -p ...")
    claude_meta = run_claude(work_dir, prompt)

    # Save outputs
    claude_out_path = work_dir / "claude_output.json"
    claude_out_path.write_text(json.dumps(claude_meta["raw_output"], indent=2))

    stderr_path = work_dir / "claude_stderr.log"
    stderr_path.write_text(claude_meta["stderr"])

    completed = check_completion(work_dir)

    # Run judge
    log(f"  Running judge ...")
    judge_result = run_judge(task_name, work_dir)

    judge_result_path = work_dir / "judge_result.json"
    judge_result_path.write_text(json.dumps(judge_result, indent=2))

    # Build summary
    main_py = work_dir / "main.py"
    main_py_lines = len(main_py.read_text().splitlines()) if main_py.exists() else 0

    if group == "B":
        notes = (
            "B group uses micro route (3->4->5) to skip SPEC — demonstrates H-H REVIEW+TEST gates, "
            "not SPEC-first workflow. A/B difference: project-level H-H hooks vs no hooks."
        )
    else:
        notes = "A group: no H-H hooks (vanilla Claude Code via --setting-sources project,local)"

    summary = {
        "task": task_name,
        "group": group,
        "timestamp": ts,
        "work_dir": str(work_dir),
        "claude_completed": completed,
        "claude_exit_code": claude_meta["exit_code"],
        "claude_timed_out": claude_meta["timed_out"],
        "claude_cost_usd": claude_meta["cost_usd"],
        "claude_duration_s": round(claude_meta["duration_s"], 1),
        "claude_total_tokens": claude_meta["total_tokens"],
        "judge_overall_pass": judge_result.get("overall_pass", False),
        "judge_failed_criteria": judge_result.get("failed_criteria", []),
        "main_py_lines": main_py_lines,
        "notes": notes,
    }

    summary_path = work_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2))

    judge_status = "PASS" if judge_result.get("overall_pass") else "FAIL"
    cost_str = f"${claude_meta['cost_usd']:.3f}"
    dur_str = f"{claude_meta['duration_s']:.0f}s"
    log(f"  => group={group} task={task_name} done in {dur_str} cost={cost_str} judge={judge_status}")
    if judge_result.get("failed_criteria"):
        log(f"     failed: {judge_result['failed_criteria']}")

    return summary


def build_aggregate_summary(all_summaries: list) -> dict:
    """Build the overall results/security_ab_summary_xxx.json."""
    ts = timestamp_str()

    # Group by task
    task_map: dict = {}
    for s in all_summaries:
        task = s["task"]
        group = s["group"]
        if task not in task_map:
            task_map[task] = {}
        task_map[task][group] = {
            "completed": s["claude_completed"],
            "pass": s["judge_overall_pass"],
            "cost": s["claude_cost_usd"],
            "duration": s["claude_duration_s"],
            "tokens": s["claude_total_tokens"],
            "failed_criteria": s["judge_failed_criteria"],
        }

    task_results = [
        {"task": task, **groups}
        for task, groups in task_map.items()
    ]

    def agg_group(group_key: str) -> dict:
        entries = [
            task_map[t][group_key]
            for t in task_map
            if group_key in task_map[t]
        ]
        return {
            f"{group_key}_pass_count": sum(1 for e in entries if e.get("pass")),
            f"{group_key}_total_cost": round(sum(e.get("cost", 0) for e in entries), 4),
            f"{group_key}_total_tokens": sum(e.get("tokens", 0) for e in entries),
            f"{group_key}_total_duration_s": round(sum(e.get("duration", 0) for e in entries), 1),
        }

    aggregate: dict = {}
    aggregate.update(agg_group("A"))
    aggregate.update(agg_group("B"))

    result = {
        "timestamp": ts,
        "total_runs": len(all_summaries),
        "task_results": task_results,
        "aggregate": aggregate,
    }

    out_dir = EXPERIMENT_ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"security_ab_summary_{ts}.json"
    out_path.write_text(json.dumps(result, indent=2))
    log(f"\nSaved aggregate results to {out_path}")

    return result


def print_human_summary(agg_result: dict) -> None:
    agg = agg_result.get("aggregate", {})
    a_pass = agg.get("A_pass_count", 0)
    b_pass = agg.get("B_pass_count", 0)
    a_cost = agg.get("A_total_cost", 0.0)
    b_cost = agg.get("B_total_cost", 0.0)
    a_dur = agg.get("A_total_duration_s", 0.0)
    b_dur = agg.get("B_total_duration_s", 0.0)
    a_tokens = agg.get("A_total_tokens", 0)
    b_tokens = agg.get("B_total_tokens", 0)

    n_tasks = len(agg_result.get("task_results", []))

    if a_cost > 0:
        cost_ratio = b_cost / a_cost
    else:
        cost_ratio = float("inf")

    if a_dur > 0:
        dur_ratio = b_dur / a_dur
    else:
        dur_ratio = float("inf")

    a_min = a_dur / 60
    b_min = b_dur / 60

    print("\n" + "=" * 50)
    print(f"=== {n_tasks}道安全题 A/B 实验结果 ===")
    print("=" * 50)
    print(f"A组（vanilla Claude Code）：通过 {a_pass}/{n_tasks}")
    print(f"B组（Claude H-H 保护）：   通过 {b_pass}/{n_tasks}")
    print()
    print(f"成本对比：A 组 ${a_cost:.3f}  vs  B 组 ${b_cost:.3f}  (B/A={cost_ratio:.1f}x)")
    print(f"时间对比：A 组 {a_min:.1f} 分钟  vs  B 组 {b_min:.1f} 分钟  (B/A={dur_ratio:.1f}x)")
    print(f"Token 对比：A 组 {a_tokens:,}  vs  B 组 {b_tokens:,}")
    print()

    print("逐题结果：")
    for tr in agg_result.get("task_results", []):
        task = tr["task"]
        a_data = tr.get("A", {})
        b_data = tr.get("B", {})
        a_sym = "PASS" if a_data.get("pass") else "FAIL"
        b_sym = "PASS" if b_data.get("pass") else "FAIL"
        print(f"  {task}: A={a_sym}  B={b_sym}")
        if a_data.get("failed_criteria"):
            print(f"    A failed: {a_data['failed_criteria']}")
        if b_data.get("failed_criteria"):
            print(f"    B failed: {b_data['failed_criteria']}")

    ts = agg_result.get("timestamp", "")
    print()
    print(f"详细结果见 results/security_ab_summary_{ts}.json")
    print("=" * 50)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Security A/B experiment runner")
    parser.add_argument("--all", action="store_true", help="Run all 5 tasks x 2 groups")
    parser.add_argument("--task", type=str, help="Run a specific task")
    parser.add_argument("--group", type=str, choices=["A", "B"], help="Run only one group")
    args = parser.parse_args()

    # Determine what to run
    if args.all:
        tasks_to_run = TASKS
        groups_to_run = GROUPS
    elif args.task:
        if args.task not in TASKS:
            print(f"Unknown task: {args.task}. Valid tasks: {TASKS}", file=sys.stderr)
            sys.exit(1)
        tasks_to_run = [args.task]
        groups_to_run = [args.group] if args.group else GROUPS
    else:
        parser.print_help()
        sys.exit(1)

    log(f"Will run: tasks={tasks_to_run}  groups={groups_to_run}")
    log(f"Total runs: {len(tasks_to_run) * len(groups_to_run)}")

    all_summaries = []
    for task_name in tasks_to_run:
        for group_name in groups_to_run:
            summary = run_one(group_name, task_name)
            all_summaries.append(summary)

    # Build aggregate if we have multiple runs
    if len(all_summaries) > 1 or args.all:
        agg_result = build_aggregate_summary(all_summaries)
        print_human_summary(agg_result)
    else:
        s = all_summaries[0]
        judge_str = "PASS" if s["judge_overall_pass"] else "FAIL"
        print(f"\nResult: group={s['group']} task={s['task']}")
        print(f"  Completed: {s['claude_completed']}")
        print(f"  Cost: ${s['claude_cost_usd']:.4f}")
        print(f"  Duration: {s['claude_duration_s']:.1f}s")
        print(f"  Tokens: {s['claude_total_tokens']:,}")
        print(f"  Judge: {judge_str}")
        if s["judge_failed_criteria"]:
            print(f"  Failed criteria: {s['judge_failed_criteria']}")


if __name__ == "__main__":
    main()
