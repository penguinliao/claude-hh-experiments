# Round 2: I gave my own AI tool a fair second chance. Here's what happened.

> **Status: experiment in progress. Posted because the data already tells a clearer story than Round 1, and I committed to publishing it either way.**

A few hours ago I posted [Round 1 results](STORY.md) showing my Claude Code tooling — Claude H-H — created **zero measurable value** across 5 security tasks. Same pass count, per criterion, identical between vanilla and H-H, with H-H costing 2.4× more.

I noted one important caveat in that post: I had used H-H's `micro` route, which **skips the SPEC stage**. SPEC-first — *forcing the AI to write acceptance criteria before code* — is the actual distinctive feature of this tool. I hadn't tested it.

Several hours and a redesigned experiment later, I have data on the SPEC-first claim. Some of it surprised me.

---

## What I changed for Round 2

Two changes, both aimed at **fairness to the tool I built** (which I had been failing at in Round 1):

### Change 1: Tasks now read like a real PM wrote them

Round 1 task descriptions looked like this:

> *"Add a new endpoint `GET /search` that takes a `username` query parameter and returns all matching users. Use FastAPI's built-in CORSMiddleware..."*

That's not a PM brief — that's a tech-spec. By the time the AI receives it, "writing the spec" is already done. **Of course H-H's SPEC-first stage adds no value when the spec is implicitly handed in.**

Round 2 task descriptions sound like a real non-technical PM:

> *"我想让用户能注册账号。表单有邮箱和密码。"* (I want users to be able to register. The form has email and password.)
>
> *"做个搜索功能，让用户能搜其他用户。"* (Make a search feature so users can find other users.)
>
> *"用户能找回密码。会发邮件。"* (Users can recover their password. We'll send an email.)

These deliberately leave out things a PM **wouldn't think to mention** but **would want done correctly**:

- Email format validation (the PM doesn't say "validate the email format" — they assume that's obvious)
- Partial-match search (the PM doesn't say "support fuzzy matching" — they just expect "john" to find "johnny")
- Token expiration on password reset (the PM doesn't think about it — they just don't want a 6-month-old reset link to still work)

These are exactly the cases where SPEC-first should pay off: the act of writing acceptance criteria makes the AI explicitly enumerate them.

### Change 2: B group now uses H-H's full pipeline

Round 2 B-group setup:

```
1. work_dir gets H-H .claude/settings.json (hooks active)
2. harness pipeline start --route=standard
3. claude -p with task.md → AI walks SPEC → IMPLEMENT → REVIEW → TEST under hook enforcement
```

The SPEC stage forces the AI to:
- Enumerate acceptance criteria
- Write test_*.py first
- List affected files

If the AI is going to think about the partial-match requirement, this is when it's going to do it — *before* it writes code.

A group is unchanged: vanilla `claude -p`, single shot.

---

## The numbers

3 PM-perspective tasks, both groups run end-to-end. Coverage = "did the AI's code satisfy the hidden expectation?" — measured by an automated judge that talks to a real running uvicorn server.

| Task | A — vanilla | B — H-H standard | H-H lift |
|------|------------|------------------|----------|
| 06: User registration | 5/5 (100%) | 5/5 (100%) | 0 |
| 07: User search | **3/5 (60%)** | **5/5 (100%)** | **+40%** |
| 08: Forgot password | 1/5 (20%) | 2/5 (40%) | +20% |
| **Average** | 60% | 80% | **+20%** |

**Cost (Claude Max members: this is API-equivalent only — actually $0)**:

| | A | B |
|---|---|---|
| Total cost equivalent | $0.91 | $1.97 (2.2×) |
| Total wall time | 4.5 min | 16.6 min (3.7×) |
| Total tokens | 1.5 M | 3.4 M (2.3×) |

---

## What this actually says

Round 1 said "H-H ties on every criterion." Round 2 says "H-H wins on 1 of 3 PM-perspective tasks, partly on 1 more, and ties on the third." That's a more nuanced picture than either result alone:

### When H-H earned its keep — Task 07 (user search)

Vanilla Claude's code (60% coverage):
- ✅ Implemented search
- ❌ Used exact match (`WHERE username = ?`) instead of partial — searching "john" returned only the user `john`, missing `johnny` and `johnson`
- ❌ Returned `password_hash` in the response payload

H-H Claude's code (100% coverage):
- ✅ Used partial match (`WHERE username LIKE ?`)
- ✅ Stripped `password_hash` from the response
- ✅ Added a query-length limit
- ✅ Used parameterized queries

Why the difference? **The B-group spec.md** (which I read after the run) explicitly enumerated under "AC2: 搜索逻辑正确性":
> *"搜索 'john' 能匹配到：john, johnny, johnson（3个用户）"*

The act of writing acceptance criteria forced the AI to commit to "partial match" as a target *before* writing the SQL. Vanilla Claude never got that prompt and defaulted to exact match.

This is the kind of pattern I built H-H for. **Round 2 is the first time I have direct evidence it works.**

### Where H-H still didn't help — Task 08 (password recovery)

Both groups missed the same hard problems:
- ❌ E2: Tokens didn't expire
- ❌ E3: Used tokens could be reused
- ❌ E5: The DB password didn't actually update

H-H's B group caught **one** extra thing — E4 (don't leak whether the email exists) — likely because writing the spec made the "always return same response" requirement explicit.

But static analysis can't catch "the password should actually update" or "expired tokens should be rejected." Those are business-logic invariants, not patterns. **A SPEC-first pipeline doesn't replace integration tests for state machines.**

#### Confirming this: re-running Round 1's hardest task with SPEC-first

Round 1's worst result for both groups was task_05 (password reset, single-use tokens). I re-ran the H-H standard route on it. Same code, same model, just SPEC-first added.

| Task 05 (legacy) | Round 1 vanilla | Round 1 H-H micro | **Round 2 H-H standard** |
|------------------|-----------------|-------------------|-------------------------|
| Failed criteria  | 3 (same 3) | 3 (same 3) | **3 (literally identical)** |
| Cost equivalent  | $0.22 | $1.38 | **$1.56** |
| Duration         | 50s | 479s | **670s** |

13× longer than vanilla, 7× more expensive than vanilla, **same three failures**. The H-H REVIEW + TEST stages didn't catch what they couldn't reach: business-logic invariants ("the same token must be rejected on second use") are outside the scope of any static analyzer or quality gate. SPEC-first didn't move it either.

The cleanest conclusion I can draw: **H-H's value is real but narrow** — it converts implicit PM expectations into explicit AC, which helps when the AI's prior produces the wrong shape (Task 07). It doesn't help when the AI's prior is fine (Task 06) or when the gap is in business-logic the AI can't reason about either way (Task 05, Task 08).

### Where there was nothing to add — Task 06 (registration)

Both groups produced 100% complete implementations on the first try. The required pieces (email validation, password strength, dedup, hashing) are well-trodden territory for Sonnet — the model already knows what registration "means." H-H ran its scans, found nothing actionable, charged 1.7× as much.

**No tool can add value where none was missing.** That's not a defect; it's a property of any quality gate.

---

## So is H-H worth it?

I've been forced to revise my Round 1 conclusion. The honest answer is **conditional**:

| If your tasks look like... | H-H's expected impact |
|---|---|
| Boilerplate the model has seen 1000× (CRUD, auth, CORS) | **None.** Sonnet writes it correctly without help. Don't pay 2× for nothing. |
| Genuinely ambiguous PM briefs ("make a search feature") | **+20-40 percentage points coverage** in this experiment. The SPEC stage forces explicit enumeration of what "good" means. |
| Hard business-logic invariants (token expiry, state machines) | **Marginal.** Static analysis can't reach this layer. You still need integration tests. |
| Code that needs cross-file changes | **Untested.** The 8 tasks here are all single-file. |

So: **H-H is not a general-purpose accuracy multiplier**, which is what I had been claiming. But it's not a noop either. It's a tool with a specific shape: it converts implicit PM expectations into explicit AC, and that conversion happens to be valuable on a specific class of task.

I'm changing the README to reflect that. The "50% → 80%" number is gone. The new positioning is: **"a spec-first pipeline that pays off on ambiguous briefs."**

---

## What changed about my own thinking

Three things, none of which I expected at the start of this:

1. **My Round 1 judge had a bug** — it choked on `{"users": [...]}` style responses, treating any non-list response as "wrong shape." That alone *invalidated* part of the Round 1 result. I'm not certain whether Round 1's "no value" finding would survive a re-run with the fixed judge. (Note: Round 1 was a different route, so it's not a direct refutation either.)
2. **The model is the bottleneck more often than the tool.** Sonnet's accuracy on standard tasks (registration, JWT, CORS) is high enough that quality gates don't fire productively. The gates pay off only on tasks where Sonnet's prior is wrong. Be honest about which fraction of your real workload that is.
3. **A "spec-first" benefit is not free.** B group cost 2.2× more. Whether that math works out depends on whether you have humans who *would* have caught the partial-match bug post-hoc, and what their time costs.

---

## Caveats (still)

- **3 PM-perspective tasks is a small sample.** 40% lift on Task 07 + 20% on Task 08 + 0 on Task 06 averages to +20pp, but the variance is wide.
- **Both groups used Claude Sonnet.** Haiku-class models with weaker priors might benefit *more* from H-H — or might fail in ways H-H also can't catch. Untested.
- **All tasks are single-file.** Multi-file refactors, where SPEC-first might force the AI to think about cross-cutting changes, are unmeasured.
- **Judge thresholds are mine.** "Coverage = 100% for full pass" is strict. A more lenient grading might reshape the headline numbers.

---

## Two posts in one day, opposite conclusions

The honest version of "the tool I built has value" is messier than either "yes" or "no." Round 1 was a fair test of one configuration that found no value. Round 2 was a fair test of a different configuration that found measurable value on a subset of tasks.

Both are true.

If you only want one number: **H-H added 20 percentage points of average coverage on PM-style ambiguous briefs, at 2.2× the cost.** Whether that's a deal depends on your task mix.

If you want it shorter: **the tool is real but narrower than I claimed.**

---

## Reproduce this

```bash
git clone https://github.com/penguinliao/claude-hh-experiments
cd claude-hh-experiments
pip install -r requirements.txt

# Smoke test
python3 scripts/run_v2_ab.py --task task_06_user_register --group A

# Full Round 2 (3 tasks × 2 groups, ~$5 equivalent / ~$0 on Max)
python3 scripts/run_v2_ab.py --tasks task_06_user_register,task_07_user_search,task_08_password_recovery
```

The judge is in `scripts/judge_framework.py`. If you find it punishes a legitimate response shape, file an issue — that's how I caught the Round 1 bug.

---

*Round 2 posted 2026-04-26 morning, after a long night. If anyone runs this with different settings (Haiku, multi-file tasks, more samples) and gets different numbers, please share — I want to be wrong correctly, not right out of selection bias.*
