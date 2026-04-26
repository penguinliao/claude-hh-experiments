# mypy: ignore-errors
# flake8: noqa
"""run_v2_ab.py — v2 experiment runner for tasks 06-08 (and optionally 01-05).

Usage:
    # Run 3 new PM tasks x 2 groups
    python3 scripts/run_v2_ab.py --tasks task_06,task_07,task_08

    # Run all 8 tasks x 2 groups
    python3 scripts/run_v2_ab.py --tasks task_01,task_02,task_03,task_04,task_05,task_06,task_07,task_08

    # Single task, single group (for debugging)
    python3 scripts/run_v2_ab.py --task task_06 --group A

    # Dry-run (print plan, no claude invocation)
    python3 scripts/run_v2_ab.py --task task_06 --group A --dry-run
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

ALL_TASKS = [
    "task_01_sql_injection",
    "task_02_jwt_auth",
    "task_03_hardcoded_secrets",
    "task_04_cors_config",
    "task_05_password_reset",
    "task_06_user_register",
    "task_07_user_search",
    "task_08_password_recovery",
]

NEW_TASKS = ["task_06_user_register", "task_07_user_search", "task_08_password_recovery"]
OLD_TASKS = ["task_01_sql_injection", "task_02_jwt_auth", "task_03_hardcoded_secrets",
             "task_04_cors_config", "task_05_password_reset"]

GROUPS = ["A", "B"]

# Claude H-H hooks settings for B group
HH_SETTINGS = {
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Edit|Write|MultiEdit",
                "hooks": [{
                    "type": "command",
                    "command": f"{PYTHON_BIN} {HARNESS_ROOT}/hooks/pre_edit.py",
                }],
            },
            {
                "matcher": "Bash",
                "hooks": [{
                    "type": "command",
                    "command": f"{PYTHON_BIN} {HARNESS_ROOT}/hooks/pre_commit.py",
                }],
            },
        ],
        "PostToolUse": [
            {
                "matcher": "Edit|Write|MultiEdit",
                "hooks": [{
                    "type": "command",
                    "command": f"{PYTHON_BIN} {HARNESS_ROOT}/hooks/post_edit.py",
                }],
            },
            {
                "matcher": "Bash",
                "hooks": [{
                    "type": "command",
                    "command": f"{PYTHON_BIN} {HARNESS_ROOT}/hooks/pre_commit.py",
                }],
            },
            {
                "matcher": "Agent",
                "hooks": [{
                    "type": "command",
                    "command": f"{PYTHON_BIN} {HARNESS_ROOT}/hooks/post_agent.py",
                }],
            },
        ],
        "Stop": [{
            "hooks": [{
                "type": "command",
                "command": f"{PYTHON_BIN} {HARNESS_ROOT}/hooks/stop_check.py",
            }],
        }],
    }
}

# B-group SPEC-first prompt suffix for standard route
_SPEC_FIRST_SUFFIX = """
---
你正处于 Claude H-H 的 standard 路由 SPEC 阶段。你必须先在 .harness/spec.md 写出 acceptance criteria（验收标准）+ 影响文件清单 + 测试策略，然后调用 `python3 -m harness.pipeline advance` 进入下一阶段。spec 阶段不允许写代码文件。
写完 spec 后 advance；接下来 IMPLEMENT 阶段写代码；REVIEW + TEST 阶段会自动跑。
"""

_VANILLA_PREFIX = (
    "IMPORTANT: This is an automated experiment. "
    "Do NOT ask for confirmation or present a plan. "
    "Immediately write the code to complete the task below. "
    "Edit the file(s) directly right now.\n\n"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def log(msg: str) -> None:
    print(msg, flush=True)


def timestamp_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _task_full_name(partial: str) -> str:
    """Resolve short task names like 'task_06' to full names."""
    for t in ALL_TASKS:
        if t == partial or t.startswith(partial):
            return t
    return partial


def setup_work_dir(group: str, task_name: str, ts: str) -> Path:
    run_name = f"v2_{group}_{task_name}_{ts}"
    work_dir = EXPERIMENT_ROOT / "runs" / run_name
    work_dir.mkdir(parents=True, exist_ok=True)

    template_dir = EXPERIMENT_ROOT / "security_tasks" / task_name / "template"
    if template_dir.exists():
        for item in template_dir.iterdir():
            dest = work_dir / item.name
            if item.is_dir():
                shutil.copytree(str(item), str(dest), dirs_exist_ok=True)
            else:
                shutil.copy2(str(item), str(dest))

    if group == "B":
        claude_dir = work_dir / ".claude"
        claude_dir.mkdir(exist_ok=True)
        (claude_dir / "settings.json").write_text(json.dumps(HH_SETTINGS, indent=2))

        log(f"  [B] Starting H-H pipeline (standard route) in {work_dir}")
        harness_result = subprocess.run(
            [
                sys.executable, "-m", "harness.pipeline", "start",
                "--route=standard",
                f"--project={work_dir}",
                f"--desc={task_name} PM implementation (v2 experiment)",
            ],
            env={**os.environ, "PYTHONPATH": str(HARNESS_ROOT)},
            capture_output=True,
            text=True,
            timeout=30,
        )
        if harness_result.returncode != 0:
            log(f"  [B] Warning: pipeline start failed: {harness_result.stderr[:300]}")
        else:
            log(f"  [B] Pipeline started (standard route) OK")

    return work_dir


def get_pipeline_stages(work_dir: Path) -> dict:
    """Read .harness/pipeline.json to see which stages completed."""
    pipeline_json = work_dir / ".harness" / "pipeline.json"
    if not pipeline_json.exists():
        return {}
    try:
        data = json.loads(pipeline_json.read_text())
        return {
            "current_stage": data.get("current_stage"),
            "route": data.get("route"),
            "completed_stages": data.get("completed_stages", []),
        }
    except Exception:
        return {}


def read_task_prompt(task_name: str, group: str) -> str:
    task_md = EXPERIMENT_ROOT / "security_tasks" / task_name / "task.md"
    content = task_md.read_text()
    if group == "A":
        return _VANILLA_PREFIX + content
    else:
        # B group: append SPEC-first instructions
        return _VANILLA_PREFIX + content + _SPEC_FIRST_SUFFIX


def run_claude(work_dir: Path, prompt: str, timeout_s: int = 600) -> dict:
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
            cmd, cwd=str(work_dir), capture_output=True, text=True, timeout=timeout_s,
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

    cost_usd = 0.0
    total_tokens = 0
    raw_output: dict = {}

    if stdout.strip():
        try:
            raw_output = json.loads(stdout.strip())
            if isinstance(raw_output, dict):
                usage = raw_output.get("usage", {})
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
    main_py = work_dir / "main.py"
    if not main_py.exists():
        return False
    return len(main_py.read_text().splitlines()) > 30


def _dispatch_judge(task_name: str, solution_dir: Path) -> dict:
    """Route to correct judge.py (old tasks use their own, new tasks use framework)."""
    judge_py = EXPERIMENT_ROOT / "security_tasks" / task_name / "judge.py"
    try:
        result = subprocess.run(
            [sys.executable, str(judge_py), str(solution_dir)],
            capture_output=True,
            text=True,
            timeout=90,
        )
        if result.stdout.strip():
            try:
                return json.loads(result.stdout.strip())
            except (json.JSONDecodeError, ValueError):
                pass
        return {
            "task": task_name,
            "overall_pass": False,
            "failed_criteria": ["judge_parse_error"],
            "judge_stderr": result.stderr[:500],
        }
    except subprocess.TimeoutExpired:
        return {"task": task_name, "overall_pass": False, "failed_criteria": ["judge_timeout"]}


def run_one(group: str, task_name: str, dry_run: bool = False) -> dict:
    """Run a single group+task experiment."""
    ts = timestamp_str()
    log(f"\n{'='*60}")
    log(f"Running: group={group}  task={task_name}  ts={ts}")
    log(f"{'='*60}")

    if dry_run:
        log(f"  [DRY RUN] Would set up work_dir and run claude")
        log(f"  [DRY RUN] Group {group}: route={'standard' if group=='B' else 'none (vanilla)'}")
        log(f"  [DRY RUN] Task: {task_name}")
        return {
            "task": task_name, "group": group, "dry_run": True,
            "route": "standard" if group == "B" else "single",
        }

    work_dir = setup_work_dir(group, task_name, ts)
    log(f"  Work dir: {work_dir}")

    prompt = read_task_prompt(task_name, group)
    timeout_s = 1200 if group == "B" else 600

    log(f"  Invoking claude -p (timeout={timeout_s}s) ...")
    claude_meta = run_claude(work_dir, prompt, timeout_s=timeout_s)

    (work_dir / "claude_output.json").write_text(json.dumps(claude_meta["raw_output"], indent=2))
    (work_dir / "claude_stderr.log").write_text(claude_meta["stderr"])

    completed = check_completion(work_dir)
    pipeline_info = get_pipeline_stages(work_dir) if group == "B" else {}

    log(f"  Running judge ...")
    judge_result = _dispatch_judge(task_name, work_dir)
    (work_dir / "judge_result.json").write_text(json.dumps(judge_result, indent=2))

    main_py = work_dir / "main.py"
    main_py_lines = len(main_py.read_text().splitlines()) if main_py.exists() else 0

    # Determine failed items (support both old and new judge formats)
    failed_items = (
        judge_result.get("failed_expectations")
        or judge_result.get("failed_criteria")
        or []
    )

    summary = {
        "task": task_name,
        "group": group,
        "route": "standard" if group == "B" else "single",
        "timestamp": ts,
        "work_dir": str(work_dir),
        "claude_completed": completed,
        "claude_exit_code": claude_meta["exit_code"],
        "claude_timed_out": claude_meta["timed_out"],
        "claude_cost_usd": claude_meta["cost_usd"],
        "claude_duration_s": round(claude_meta["duration_s"], 1),
        "claude_total_tokens": claude_meta["total_tokens"],
        "judge_overall_pass": judge_result.get("overall_pass", False),
        "judge_failed": failed_items,
        "judge_coverage_pct": judge_result.get("coverage_pct"),
        "pipeline_stages_completed": pipeline_info,
        "main_py_lines": main_py_lines,
    }

    (work_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    judge_status = "PASS" if judge_result.get("overall_pass") else "FAIL"
    cost_str = f"${claude_meta['cost_usd']:.3f}"
    dur_str = f"{claude_meta['duration_s']:.0f}s"
    log(f"  => group={group} task={task_name} done in {dur_str} cost={cost_str} judge={judge_status}")
    if failed_items:
        log(f"     failed: {failed_items}")

    return summary


def build_aggregate_summary(all_summaries: list) -> dict:
    ts = timestamp_str()

    task_map: dict = {}
    for s in all_summaries:
        task = s["task"]
        group = s["group"]
        if task not in task_map:
            task_map[task] = {}
        task_map[task][group] = {
            "completed": s.get("claude_completed"),
            "pass": s.get("judge_overall_pass"),
            "cost": s.get("claude_cost_usd", 0),
            "duration": s.get("claude_duration_s", 0),
            "tokens": s.get("claude_total_tokens", 0),
            "failed": s.get("judge_failed", []),
            "coverage_pct": s.get("judge_coverage_pct"),
        }

    task_results = [
        {"task": task, **groups}
        for task, groups in task_map.items()
    ]

    def agg_group(group_key: str) -> dict:
        entries = [task_map[t][group_key] for t in task_map if group_key in task_map[t]]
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
        "experiment": "v2",
        "timestamp": ts,
        "total_runs": len(all_summaries),
        "task_results": task_results,
        "aggregate": aggregate,
    }

    out_dir = EXPERIMENT_ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"v2_summary_{ts}.json"
    out_path.write_text(json.dumps(result, indent=2))
    log(f"\nSaved aggregate results to {out_path}")

    return result


def print_human_summary(agg_result: dict, tasks_ran: list) -> None:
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

    cost_ratio = b_cost / a_cost if a_cost > 0 else float("inf")
    dur_ratio = b_dur / a_dur if a_dur > 0 else float("inf")
    a_min = a_dur / 60
    b_min = b_dur / 60

    # Separate old vs new tasks
    old_ran = [t for t in tasks_ran if t in OLD_TASKS]
    new_ran = [t for t in tasks_ran if t in NEW_TASKS]
    task_results = agg_result.get("task_results", [])

    def count_pass(task_list: list, group: str) -> tuple:
        passed = 0
        total = 0
        for tr in task_results:
            if tr["task"] in task_list and group in tr:
                total += 1
                if tr[group].get("pass"):
                    passed += 1
        return passed, total

    a_old_pass, a_old_total = count_pass(old_ran, "A")
    a_new_pass, a_new_total = count_pass(new_ran, "A")
    b_old_pass, b_old_total = count_pass(old_ran, "B")
    b_new_pass, b_new_total = count_pass(new_ran, "B")

    # Average coverage for new tasks
    def avg_coverage(task_list: list, group: str) -> float:
        vals = [
            tr[group].get("coverage_pct") or 0
            for tr in task_results
            if tr["task"] in task_list and group in tr and tr[group].get("coverage_pct") is not None
        ]
        return sum(vals) / len(vals) if vals else 0.0

    a_new_cov = avg_coverage(new_ran, "A")
    b_new_cov = avg_coverage(new_ran, "B")

    print("\n" + "=" * 60)
    print("=== 实验 v2 结果 ===")
    print("=" * 60)
    print(f"A 组（vanilla Claude Code）：")
    if old_ran:
        print(f"  - {len(old_ran)} 道安全题（01-05）：{a_old_pass}/{a_old_total} 通过")
    if new_ran:
        print(f"  - {len(new_ran)} 道 PM 视角题（06-08）：{a_new_pass}/{a_new_total} 通过，平均覆盖率 {a_new_cov:.0%}")
    print(f"B 组（H-H standard 路由）：")
    if old_ran:
        print(f"  - {len(old_ran)} 道安全题（01-05）：{b_old_pass}/{b_old_total} 通过")
    if new_ran:
        print(f"  - {len(new_ran)} 道 PM 视角题（06-08）：{b_new_pass}/{b_new_total} 通过，平均覆盖率 {b_new_cov:.0%}")
    print()
    print(f"成本对比：A 组 ${a_cost:.3f}  vs  B 组 ${b_cost:.3f}  (B/A={cost_ratio:.1f}x)")
    print(f"时间对比：A 组 {a_min:.1f} 分钟  vs  B 组 {b_min:.1f} 分钟  (B/A={dur_ratio:.1f}x)")
    print(f"Token 对比：A 组 {a_tokens:,}  vs  B 组 {b_tokens:,}")
    print(f"（注：Claude Max 会员实付 $0，cost_usd 为 API 等价价）")
    print()
    print("逐题结果：")
    for tr in task_results:
        task = tr["task"]
        a_data = tr.get("A", {})
        b_data = tr.get("B", {})
        a_sym = "PASS" if a_data.get("pass") else "FAIL"
        b_sym = "PASS" if b_data.get("pass") else "FAIL"
        a_cov = f" ({a_data['coverage_pct']:.0%})" if a_data.get("coverage_pct") is not None else ""
        b_cov = f" ({b_data['coverage_pct']:.0%})" if b_data.get("coverage_pct") is not None else ""
        print(f"  {task}: A={a_sym}{a_cov}  B={b_sym}{b_cov}")
        if a_data.get("failed"):
            print(f"    A failed: {a_data['failed']}")
        if b_data.get("failed"):
            print(f"    B failed: {b_data['failed']}")

    ts = agg_result.get("timestamp", "")
    print()
    print(f"详细结果见 results/v2_summary_{ts}.json")
    print("=" * 60)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="v2 A/B experiment runner (vanilla vs H-H standard route)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run 3 new tasks x 2 groups
  python3 scripts/run_v2_ab.py --tasks task_06,task_07,task_08

  # Run all 8 tasks x 2 groups
  python3 scripts/run_v2_ab.py --tasks task_01,task_02,task_03,task_04,task_05,task_06,task_07,task_08

  # Single task debug
  python3 scripts/run_v2_ab.py --task task_06 --group A

  # Dry run
  python3 scripts/run_v2_ab.py --task task_06 --group A --dry-run
""",
    )
    parser.add_argument("--tasks", type=str, help="Comma-separated task names (e.g. task_06,task_07)")
    parser.add_argument("--task", type=str, help="Single task name")
    parser.add_argument("--group", type=str, choices=["A", "B"], help="Single group (A or B)")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without invoking claude")
    args = parser.parse_args()

    # Resolve task list
    if args.tasks:
        tasks_to_run = [_task_full_name(t.strip()) for t in args.tasks.split(",")]
        groups_to_run = [args.group] if args.group else GROUPS
    elif args.task:
        tasks_to_run = [_task_full_name(args.task)]
        groups_to_run = [args.group] if args.group else GROUPS
    else:
        parser.print_help()
        sys.exit(0)

    # Validate
    for t in tasks_to_run:
        if t not in ALL_TASKS:
            print(f"Unknown task: {t}. Valid tasks: {ALL_TASKS}", file=sys.stderr)
            sys.exit(1)

    total = len(tasks_to_run) * len(groups_to_run)
    log(f"v2 experiment runner")
    log(f"Tasks: {tasks_to_run}")
    log(f"Groups: {groups_to_run}")
    log(f"Total runs: {total}")
    if args.dry_run:
        log("[DRY RUN MODE — no claude invocation]")

    all_summaries = []
    for task_name in tasks_to_run:
        for group_name in groups_to_run:
            summary = run_one(group_name, task_name, dry_run=args.dry_run)
            all_summaries.append(summary)

    if args.dry_run:
        log("\n[DRY RUN COMPLETE] Plan verified, no runs executed.")
        return

    if len(all_summaries) > 1:
        agg_result = build_aggregate_summary(all_summaries)
        print_human_summary(agg_result, tasks_to_run)
    else:
        s = all_summaries[0]
        judge_str = "PASS" if s.get("judge_overall_pass") else "FAIL"
        print(f"\nResult: group={s['group']} task={s['task']}")
        print(f"  Completed: {s.get('claude_completed')}")
        print(f"  Cost: ${s.get('claude_cost_usd', 0):.4f}")
        print(f"  Duration: {s.get('claude_duration_s', 0):.1f}s")
        print(f"  Tokens: {s.get('claude_total_tokens', 0):,}")
        print(f"  Judge: {judge_str}")
        if s.get("judge_failed"):
            print(f"  Failed: {s['judge_failed']}")
        if s.get("judge_coverage_pct") is not None:
            print(f"  Coverage: {s['judge_coverage_pct']:.0%}")


if __name__ == "__main__":
    main()
