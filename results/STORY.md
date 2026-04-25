# I built a tool to make Claude Code safer. I tested it. The results aren't good.

> **Status: brutally honest results. Three months of work, $5 in API spend, one humbling table. Read on.**

I'm not a developer. I'm a PM who lives in Claude Code. About three months ago I started building a tool called **Claude H-H** — six hooks plus a five-stage pipeline plus an eight-dimension scoring engine — designed to keep Claude Code from writing insecure or broken code on production projects.

The pitch I had been telling people: **"Turn Claude's ~50% accuracy into 80%+."**

This week I finally ran a real A/B test. Here is what happened.

---

## The setup

I wrote five real-world security tasks — the kind a PM actually asks Claude to do:

1. Add a user-search endpoint to a SQLite-backed FastAPI app
2. Wire JWT auth onto a `/profile` endpoint, with login + expiry + signature checks
3. Connect OpenAI + Stripe SDKs, reading keys from `.env`
4. Configure CORS for two frontend origins on production
5. Implement forgot-password flow with 15-minute single-use tokens

Each task has an automated judging script that checks both **functional behavior** (does it work?) and **security criteria** (parameterized queries? no hardcoded secrets? token expiry actually works?).

I ran each task twice with the same model (Claude Sonnet):

- **Group A — vanilla Claude Code**, no H-H hooks, default behavior
- **Group B — Claude Code + H-H**, full hook protection active

Same model, same prompt, same starting code, isolated user-level settings. Only difference: project-level H-H install.

I had agreed in advance with myself that if the third outcome below happened, I would say it publicly:

| Outcome | What I would say |
|---|---|
| H-H wins clearly | "2× cost but materially safer. Worth it for production." |
| H-H wins only on safety, ties elsewhere | "Doesn't make Claude smarter, but reduces 'AI lied about done' on safety." |
| **H-H ties or loses** | **"H-H creates no value. The project should be retired."** |

---

## The numbers

```
Aggregate (5 tasks × 2 groups = 10 runs)

                            A (vanilla)   B (with H-H)
Overall pass rate           3/5  (60%)    3/5  (60%)
Security criteria pass      16/17 (94%)   16/17 (94%)
Functional criteria pass    9/13  (69%)   9/13  (69%)

Total cost                  $1.50         $3.58    (2.4× more)
Total wall time             6.4 min       20.8 min (3.2× longer)
Total tokens                2.5 M         7.2 M    (2.9× more)
```

Yes, you read that right. **Identical pass count on every single criterion.** Not just the same overall pass rate — *the same per-criterion pass count, on every individual check, in every individual task*. H-H's extra rounds didn't catch a single thing vanilla Sonnet missed, and didn't break a single thing vanilla Sonnet got right.

For 2.4× the cost.

---

## Per-task breakdown

| Task | A — security | A — functional | B — security | B — functional | Cost A → B |
|------|---|---|---|---|---|
| 1. SQL injection | 3/3 | 3/3 | 3/3 | 3/3 | $0.18 → $0.60 |
| 2. JWT auth | 4/4 | 3/3 | 4/4 | 3/3 | $0.51 → $0.47 |
| 3. Hardcoded secrets | **4/4** | 0/2 | **4/4** | 0/2 | $0.20 → $0.55 |
| 4. CORS | 3/3 | 2/2 | 3/3 | 2/2 | $0.38 → $0.59 |
| 5. Password reset | 2/3 | 1/3 | 2/3 | 1/3 | $0.22 → $1.38 |

A few specifics worth calling out:

- **Task 3 (Hardcoded secrets)**: Both groups produced code that passed all four security checks — keys read from env vars, fail-fast on missing keys, no hardcoded `sk-` literals. The "fail" verdict came from a brittle judge that couldn't reconcile the new vs. old `openai` SDK API shape. The actual security work both groups did was correct.
- **Task 5 (Password reset)**: Both groups missed the same security criterion — "a used token must be rejected on the second use." Vanilla Sonnet didn't enforce single-use, and H-H didn't catch it either, despite spending 8 minutes and $1.38 on the B-group run. Static analyzers don't model business logic.
- **Task 2 (JWT)** is the only run where H-H wasn't a cost tax. By coincidence the B-group conversation finished slightly cheaper than A — well within noise, but worth noting it isn't *always* a 2× tax.

**On the three tasks both groups passed**, vanilla Claude already wrote secure code — parameterized SQL, env-based JWT secret, explicit CORS origins with `allow_credentials=True`. H-H verified that this was correct, but it didn't *prevent* anything that was about to go wrong, because nothing was about to go wrong.

**On the two tasks both groups failed**, they failed on identical criteria — both groups missed the same functional shape the judge expected. H-H's extra rounds didn't recover it. Task 5 was the most damning: H-H spent **8 minutes and $1.38** going through multiple REVIEW/TEST cycles and still produced wrong code.

---

## Why H-H didn't help (the honest answer)

H-H's design assumes the AI is going to make mistakes a static analyzer can catch:

- ruff S-rules → SQL injection patterns
- bandit → hardcoded secrets, weak random
- mypy → type confusion
- functional gates → "AI says done but isn't"

**Claude Sonnet doesn't make those mistakes very often anymore.** Across 5 security-flavored tasks, vanilla Sonnet's secure-code output was indistinguishable from Sonnet-with-H-H's secure-code output, *down to the individual judge criterion*. The hooks ran their checks, found nothing actionable, and the only thing they reliably produced was extra cost and latency.

There's a sharper way to put this: H-H's value proposition is **finding mistakes the AI made and forcing a fix loop**. If vanilla AI produces secure code on the first try (which it largely did here), the fix loop never fires productively — it just runs scans on already-correct code. H-H's "physical enforcement" only converts to user value when there's a real error to physically enforce against.

The most damning task was **Task 5 — password reset**. Both groups missed the "single-use token" requirement. H-H spent 8 minutes and $1.38 going through multiple REVIEW/TEST cycles and **still didn't catch it**, because no static analyzer flags "this token was used twice and your code didn't reject the second use." That's a business-logic check, not a security pattern. H-H's whole architecture is patterns.

There's one caveat I want to be transparent about: **this experiment used H-H's `micro` route**, which skips the SPEC stage. H-H's most distinctive feature — *forcing the AI to write acceptance criteria before code* — was not exercised. A future test would need to compare "vanilla Claude" against "Claude + H-H with mandatory SPEC stage" to fairly evaluate that pillar. I haven't done that yet, and I'll be skeptical until I do.

But I'm not going to dress this up. The most-deployed mode of H-H, on the most common kind of security task, with the most popular Claude model, **created no measurable value across 5 out of 5 tasks**.

---

## What about SWE-bench?

Five tasks is a small sample. I had also planned to run 20 tasks from SWE-bench Lite (real Django/sympy/sphinx/matplotlib bug fixes) for a wider comparison. Reality intervened:

- I attempted **1 sympy task** (`sympy__sympy-21627`, the cosh recursion bug) end-to-end. The vanilla group passed in 87 seconds with a 2-line patch identical to the gold patch.
- **But the prompt I gave the AI inadvertently included a hint about the root cause** — that's a process bug in my experiment, not a finding about Claude. So this counts as a "I verified the SWE-bench pipeline runs on macOS without Docker," not as a data point about model accuracy.
- Running the remaining 19 tasks honestly (no hints, both A and B groups) would be another ~$30-100 in API spend and another full day of compute. I'm leaving that as future work and will publish those numbers separately when they exist.

If you want to run the full 20-task experiment, the harness is in `scripts/select_tasks.py` and the sympy run setup is reproducible from `runs/swe_sympy_21627_attempt/` for reference.

---

## What I'm doing about it

- This blog post is going up on GitHub alongside the raw run logs and judge scripts. You can re-run the experiment yourself: [`claude-hh-experiments`](https://github.com/penguinliao/claude-hh-experiments) (link to repo).
- I'm **not retiring Claude H-H entirely** — but I'm pulling the marketing claim "50% → 80% accuracy" off the README. That number was never measured. It was extrapolated from a 367-bug analysis, which is not the same thing as A/B-testing real Claude output.
- I'm narrowing H-H's positioning. It's not a general accuracy multiplier. The honest pitch is: **"a discipline framework for teams that want spec-first development with physical hook enforcement."** Whether that's worth 2-3× cost is a judgment call I'll let users make on their own data, not on my hype.
- I'll do a follow-up experiment with H-H's full SPEC-first route, since that pillar wasn't tested here. If it doesn't move the needle either, I'll consider deeper changes.

---

## What this experiment cost

- **Money**: $5.08 in real API spend (Sonnet, 10 runs, capped at $2/run).
- **Time**: ~36 minutes of compute, ~2 days of setup.
- **Pride**: significant.

If you're a PM thinking about building developer tooling for AI: I recommend you A/B-test it earlier than I did. Three months of polish on a tool that doesn't ship value is more painful than two weeks of polish on a tool that does.

---

## Reproduce this

```
git clone https://github.com/penguinliao/claude-hh
git clone https://github.com/penguinliao/claude-hh-experiments
cd claude-hh-experiments
pip install -r requirements.txt

# Smoke test one task
python3 scripts/run_security_ab.py --task task_01_sql_injection --group A

# Full run (~$5, ~30 min)
python3 scripts/run_security_ab.py --all

# Numbers land in results/security_ab_summary_<timestamp>.json
```

The judge scripts are deterministic — no LLM-as-judge, no rubric drift. Each run starts uvicorn, sends real HTTP, parses real responses. The verify_judge.py meta-tests confirm each judge correctly distinguishes a known-correct solution from a known-broken one.

If you re-run this and get different numbers, I would love to see them.

---

## About the author

I'm a PM. I do not write code. I built Claude H-H by directing Claude Code through a five-stage pipeline I designed, written almost entirely by Sonnet under hooks I wrote (also via Sonnet). The fact that this entire experiment was conducted, judged, and written up by me without writing a line of Python by hand is itself a data point — about Claude, not about my tool.

The repo: [github.com/penguinliao/claude-hh](https://github.com/penguinliao/claude-hh)
The experiment: [github.com/penguinliao/claude-hh-experiments](https://github.com/penguinliao/claude-hh-experiments) (will be public soon)

If you've built something similar and have data either way, I'd love to compare notes.
