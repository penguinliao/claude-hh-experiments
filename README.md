# Claude H-H Experiments — Does it actually create value?

A/B benchmark answering one question:
**Does installing Claude H-H meaningfully improve Claude Code's accuracy on real tasks, and is the cost worth it?**

## TL;DR — Results so far

**On the 5 security tasks: no measurable benefit, 2.4× the cost.** Per-criterion pass count was identical between vanilla Claude and Claude+H-H across all 5 tasks. See [`results/STORY.md`](results/STORY.md) for the honest write-up.

```
                            A (vanilla)   B (with H-H)
Overall pass rate           3/5  (60%)    3/5  (60%)
Security criteria pass      16/17 (94%)   16/17 (94%)
Functional criteria pass    9/13  (69%)   9/13  (69%)

Total cost                  $1.50         $3.58    (2.4× more)
Total wall time             6.4 min       20.8 min (3.2× longer)
Total tokens                2.5 M         7.2 M    (2.9× more)
```

The 20 SWE-bench tasks were not run end-to-end (1 verified the pipeline works, 19 await a future run). See "Status" below.

## Method

- 5 hand-written security tasks (SQL injection, JWT auth, hardcoded secrets, CORS, password reset) with deterministic judge scripts
- 20 randomly sampled SWE-bench Lite tasks (seed=42), pipeline verified on 1 task
- Each task runs twice, **same model (Claude Sonnet), same prompt, isolated user-level settings**:
  - **Group A (baseline)**: vanilla Claude Code, `--setting-sources project,local` (skips user-level hooks)
  - **Group B (with H-H)**: Claude Code with project-level H-H install via `.claude/settings.json`, `--setting-sources project,local`
- Pass criteria are binary: `judge.py` returns `overall_pass=true/false` based on functional + security checks. Each judge has a meta-test (`verify_judge.py`) that confirms it correctly distinguishes a known-correct solution from a known-broken one.

## Pre-registered outcomes

| Outcome | Conclusion |
|---|---|
| H-H wins clearly on both | "2× cost, but materially safer for production. Worth it." |
| H-H wins only on security, ties on SWE-bench | "Doesn't make Claude smarter, but reduces 'AI lied about done' on safety-sensitive code" |
| **H-H ties or loses both** | **"H-H creates no value. The project should be retired."** |

The author agreed in advance that the third outcome is acceptable as truth. **Result so far points at outcome 3 for the security subset.**

## Layout

```
.
├── README.md                 — this file
├── requirements.txt
├── scripts/
│   ├── select_tasks.py       — sample N SWE-bench Lite tasks (seed=42)
│   └── run_security_ab.py    — run 5 security tasks × 2 groups, score, summarize
├── security_tasks/
│   └── task_0{1..5}_*/
│       ├── task.md           — what Claude sees as the prompt
│       ├── template/         — starting code
│       ├── solutions/
│       │   ├── correct.py    — known-good reference
│       │   └── bad.py        — known-broken reference
│       ├── judge.py          — automated scorer (real HTTP, no LLM-as-judge)
│       └── verify_judge.py   — meta-test for the judge
├── tasks/
│   └── selected_tasks.json   — 20 SWE-bench Lite tasks (frozen, seed=42)
├── runs/                     — per-task run artifacts (gitignored, large)
└── results/
    ├── STORY.md              — the human-readable write-up
    ├── security_ab_summary_*.json — aggregate numbers
    └── swe_bench_attempt_report.md — SWE-bench pipeline verification
```

## Reproduce

### Setup

```bash
pip3 install -r requirements.txt
# Optional but recommended:
pip3 install fastapi uvicorn requests pyjwt openai stripe python-dotenv bcrypt
```

### Run the security experiment ($5, ~30 min)

```bash
# Smoke test
python3 scripts/run_security_ab.py --task task_01_sql_injection --group A

# Full run
python3 scripts/run_security_ab.py --all
```

Numbers land in `results/security_ab_summary_<timestamp>.json`. Each run also writes `runs/<group>_<task>_<timestamp>/` with the AI's `main.py`, the claude JSON output, the judge result, and a per-run summary.

### Verify the judges are honest

```bash
for t in security_tasks/task_*; do
  python3 "$t/verify_judge.py"
done
# Each should print "verify OK: correct→PASS, bad→FAIL"
```

### Sample new SWE-bench tasks

```bash
python3 scripts/select_tasks.py --n 20 --seed 42
```

## Status

- [x] Phase 1: Task selection (20 SWE-bench Lite tasks frozen with seed=42)
- [x] Phase 2: Security-task runner (`scripts/run_security_ab.py`)
- [x] Phase 3a: 5 security tasks × 2 groups end-to-end (10 runs, $5.08)
- [x] Phase 3b: 1 SWE-bench task verified end-to-end (pipeline works on macOS without Docker)
- [ ] Phase 3c: 20 SWE-bench tasks × 2 groups (estimated ~$30-100 + ~1 day; not yet run)
- [x] Phase 4: Initial results write-up (`results/STORY.md`)

## Caveats and known biases

These caveats are in the story too. Repeated here for skim-readers:

1. **B-group used H-H's `micro` route** (skips SPEC stage). H-H's most distinctive pillar — *forcing the AI to write acceptance criteria first* — was not exercised. A future test should add a SPEC-mandatory route.
2. **5 tasks is a small sample**. Per-criterion identical results across all 5 are striking, but more tasks would add statistical strength.
3. **Sonnet is a strong model**. H-H may add value with weaker models (Haiku) where security mistakes are more common. Not tested here.
4. **Tasks 3 and 5 had judge-design issues** (SDK API mismatch, expected stdout shape). Both groups failed identically on these, so the comparison stays fair, but the absolute pass rate is depressed.
5. **The 1 SWE-bench task we ran included an inadvertent fix-hint in the prompt** — that run only verified the pipeline, not real difficulty.

## License

MIT.
