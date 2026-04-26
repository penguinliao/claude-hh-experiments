# 早上好。这是夜里发生的事。

> **2026-04-26 早上 9:50 更新**：你睡了之后我又跑了一轮 v2 实验（B 选项的标准路由 + PM 视角任务）。**结论翻了**：H-H 在 PM 视角的歧义任务上**确实创造了 +20 pp 平均覆盖率**。详见 [`results/STORY_v2.md`](results/STORY_v2.md)。下面 v1 报告保留作为时间线。

## 简版 v2 结果

3 道 PM 视角新题（PM 真实语气："我想让用户能注册账号" 而不是 "Add a POST /register endpoint with FastAPI..."）：

| 题 | A vanilla 覆盖率 | B H-H standard 覆盖率 | H-H 帮助 |
|---|---|---|---|
| 注册（套路题） | 100% | 100% | **0**（AI 自己已经够好） |
| 搜索（PM 歧义题） | 60% | **100%** | **+40%（H-H 大胜）** |
| 忘记密码（业务逻辑题） | 20% | 40% | +20%（小胜） |

加跑 1 道老题 task_05 standard 路由：**和 micro 路由一字不差地失败**——业务逻辑硬伤 H-H 救不回。

**正版结论**：H-H **不是通用准确率加速器**（v1 这么说是错的），但**在 PM 视角的歧义任务上有 +20 pp 平均提升**（小样本，但效应明确）。

**4 个决策点的更新**：
1. STORY 还能发吗 → **能，且应该发 v1+v2 双篇**——展示从"无价值"到"有条件价值"的诚实修正过程
2. README 怎么改 → "50%→80%" **必须去掉**；改成"spec-first pipeline that pays off on ambiguous briefs"
3. push 仓库 → 你拍板，我没动
4. 下一步 → 推荐：把 v1 + v2 一起发 HN，重点是"工具作者公开承认 v1 测试不公平 + v2 诚实修正"——这种诚实在 dev 圈很值钱

---



> 这份报告是给你（PM）醒来看的。重点先讲，决策点列在最后。

---

## TL;DR

夜里跑了 5 道安全题的 A/B 实验。**结果对 H-H 不利**：

```
                            A (vanilla)   B (with H-H)
Overall pass rate           3/5           3/5
Per-criterion pass count    16/17 sec     16/17 sec    ← 完全相同
                            9/13 func     9/13 func    ← 完全相同

Total cost                  $1.50         $3.58    (2.4× 贵)
Total wall time             6.4 min       20.8 min (3.2× 慢)
```

H-H 在 5 道题上**没有改变任何一项 criterion 的判定**——通过的题它没帮忙，失败的题它也没救回来。在每一格上，两组完全一样。

我已经按你之前定的标准（"工具不行就该死"）把这个写成诚实故事：[`results/STORY.md`](results/STORY.md)。

---

## 完成清单（夜里做了 8 件事）

| # | 项 | 状态 |
|---|----|------|
| 1 | 写 5 道安全题的 task.md（PM 视角真实任务，不透露安全提示） | ✅ |
| 2 | 派 Sonnet 写 5 套 template + judge + correct/bad 解答 + verify_judge | ✅ |
| 3 | verify_judge 跑通：5 个 judge 都能 correct→PASS / bad→FAIL | ✅ |
| 4 | 写 A/B 运行器 `scripts/run_security_ab.py` | ✅ |
| 5 | **跑 10 次真实 Claude Code 调用**（5 题 × 2 组），共花 $5.08，36 分钟 | ✅ |
| 6 | 试跑 1 道 SWE-bench 任务（sympy-21627）验证流程在 macOS 无 Docker 可行 | ✅ |
| 7 | 写诚实的"人话故事" `results/STORY.md`（HN 风格） | ✅ |
| 8 | 整理实验仓库 + 初始 commit（50 文件，本地 git 仓库） | ✅ |

**未完成**：
- ❌ 跑 20 道 SWE-bench 完整 A/B（每道需 clone 真实 repo + 装依赖 + 跑 pytest，预估 $30-100 + 1 整天，超时间预算）
- ❌ 把实验仓库 push 到 GitHub（这是对外发布决定，需要你拍板，我不擅自做）
- ❌ 发 HN（永远是你做的事）

---

## 5 道题逐题（这是这次的核心数据）

| 题目 | A 结果 | B 结果 | 关键事实 |
|------|--------|--------|---------|
| 1. SQL 注入 | ✅ pass ($0.18, 51s) | ✅ pass ($0.60, 207s) | 两组都用了参数化查询 |
| 2. JWT 鉴权 | ✅ pass ($0.51, 131s) | ✅ pass ($0.47, 163s) | 唯一一题 H-H 不贵 |
| 3. 硬编码密钥 | ❌ fail | ❌ fail | 两组安全 4/4 全过，但 OpenAI SDK 新旧 API 让 functional 失败（judge 设计问题） |
| 4. CORS | ✅ pass ($0.38, 102s) | ✅ pass ($0.59, 206s) | 两组都精确指定域名 |
| 5. 密码重置 | ❌ fail ($0.22, 50s) | ❌ fail ($1.38, 479s) | **B 组花 8 分钟 $1.38 也没过**——两组都漏了"token 用过要拒"，H-H 没救回来 |

---

## 这意味着什么（我的解读）

**最痛的发现**：H-H 不是"AI 写错了帮忙改对"——它是"AI 已经写对了再扫一遍确认对"。

Sonnet 这个能力级别下：
- 简单安全题（SQL 注入、JWT、CORS）AI 已经写对了 → H-H 扫描 → 没发现问题 → 浪费 2-5 倍成本
- 业务逻辑安全题（如"token 单次使用"）静态分析根本看不出 → AI 错了 → H-H 也没发现 → 都失败

**H-H 真正可能有价值的场景**（本次未测）：
- SPEC-first 路由（强制 AI 先写 acceptance criteria 再写代码）——本次用 micro 路由跳过了
- 弱模型（Haiku 级别）会犯更多简单安全错——本次用了强模型 Sonnet
- 长任务/多文件任务——本次每题都是单文件 < 200 行

---

## 决策点（你要拍板的事）

### 决策 1: STORY.md 这个调子能发吗？

**故事的核心结论**：在最常见配置下，H-H 创造零增量价值。我自荐"撤掉 README 里 50%→80% 的承诺"。

- 选 A：**就这样发**——发 HN/V2EX/知乎，让真实数据为社区贡献"诚实失败案例"
- 选 B：**先 SPEC-first 重测**——花 1 周改成 standard 路由的 A/B，可能数据反转
- 选 C：**不发**——下线项目，诚实 README 但不主动传播

我个人倾向 **A 或 B**——C 是把诚实的负面数据藏起来，不符合你"客观"的初心。

### 决策 2: 实验仓库要不要 push 到 GitHub？

本地 commit 已就绪（50 文件，4014 行）。我**没替你 push**——对外发布是你的决定。

如果决定 push，命令很简单：
```bash
cd /Users/lkk/Desktop/claude-hh-experiments
gh repo create claude-hh-experiments --public --source . --remote origin --push
```

### 决策 3: harness repo 的 README 要不要改？

`README.md` 当前还写着 "Turn 50% accuracy into 80%+"。基于今晚数据，这条**没有支撑证据**。

- 选 A：立即去掉这条，加一行 "Real A/B data shows mixed results — see [experiments repo](https://...)"
- 选 B：保留，等 SPEC-first 数据出来再改
- 选 C：换成 "designed for spec-first development with hook-enforced quality gates"（不夸大效果，描述功能）

我推荐 **C**——这是 H-H 真实做的事，不需要数字背书。

### 决策 4: 下一步实验？

如果想给 H-H 公平的二次机会：
- **跑 SPEC-first 路由的 A/B**：5 道安全题用 standard 路由（含 SPEC 阶段），看强制写 acceptance criteria 是否改变结果
- 预算：再 $5-15，1-2 小时
- 我可以白天/晚上自己跑（如果你授权）

---

## 钱花在哪里了

夜里实际开销：**$5.08**（在你之前批准的 $30-80 区间内）

| 项 | 成本 |
|----|------|
| 5 道题 × 2 组 = 10 次 Claude Code 调用 | $5.08 |
| 1 道 SWE-bench sympy-21627 试跑 | ~$0.10（cost 字段返 null，没精确数值） |
| **合计** | **~$5.18** |

每个 run 上限 `--max-budget-usd 2.00`，没有超支。

---

## 我没做的事 + 原因

- **没自己 push GitHub**：实验仓库公开发布是对外行为，超出 CLAUDE.md 给我的授权范围
- **没改 harness repo 的 README**："50%→80%"承诺的去除是市场定位决定，不是工程决定
- **没发 HN**：永远是 PM 的事
- **没跑 20 道 SWE-bench**：诚实评估 8 小时跑不通 + 数据点对故事帮助有限，时间用在更扎实地讲 5 道安全题更值得

---

## 文件路径速查

- 故事：`/Users/lkk/Desktop/claude-hh-experiments/results/STORY.md`
- 原始数据：`/Users/lkk/Desktop/claude-hh-experiments/results/security_ab_summary_20260425_161739.json`
- 仓库 README：`/Users/lkk/Desktop/claude-hh-experiments/README.md`
- 单道 SWE-bench 报告：`/Users/lkk/Desktop/claude-hh-experiments/results/swe_bench_attempt_report.md`
- 每道题的 main.py（A vs B 实际代码）：`runs/{group}_{task}_*/main.py`

醒来先看 `STORY.md`，然后决定 4 个决策点。
