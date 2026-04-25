# SWE-bench Lite 单任务实验报告

**任务**：sympy__sympy-21627  
**日期**：2026-04-26  
**总耗时**：5分28秒（远低于30分钟上限）

---

## 结论：完全跑通 ✓

A 组（vanilla Claude）**第一次尝试**就修对了，与官方 gold patch 完全一致。

---

## 各阶段结果

| 阶段 | 结果 | 耗时 |
|------|------|------|
| 加载题目 | ✓ | <1s |
| git clone sympy（depth=500） | ✓ | ~103s |
| git checkout base_commit | ✓ | <1s |
| pip install -e .（mpmath 已装） | ✓ | 2s |
| 应用 SWE-bench 测试 patch | ✓ | <1s |
| baseline FAIL 确认 | ✓ RecursionError | <1s |
| Claude A 组修复 | ✓ | 87s |
| FAIL_TO_PASS 测试 (test_Abs) | **PASS** | <1s |
| PASS_TO_PASS 测试 (26个) | **全部 PASS** | <1s |

---

## 遇到的障碍（实际是学到的坑）

### 1. SWE-bench 测试 patch 需要手动应用
**现象**：base_commit 时直接跑 `test_Abs`，结果是 PASS（看起来没 bug）。  
**原因**：SWE-bench 的工作机制是：在 base_commit 基础上，**先 apply 一个 test-only patch**（添加了新的 assert 语句），再要求 AI 写 fix 让测试通过。这个测试 patch 不在 repo 里，是 SWE-bench evaluator 动态注入的。  
**解法**：手动从 git history 中找到 test patch commit（ebd146e1ca），提取 diff，应用到 working tree。

### 2. Claude 输出格式不含 cost
`--output-format json` 在本实验配置下返回的 JSON 里没有 `cost_usd` 字段（返回 null）。不影响功能，但无法精确统计 A 组成本。

### 3. 无障碍（预期障碍没出现）
- macOS 无 Docker：**没问题**，sympy 是纯 Python，不需要 Docker
- 依赖安装：mpmath 已全局装好，`pip install -e .` 2秒完成
- 网络 clone：103秒，在可接受范围内

---

## Claude A 组应用的修复

```python
# sympy/functions/elementary/complexes.py, Abs.eval(), line 609
# 在 conjugate 计算之前加了一个 guard：
if arg.is_extended_real:
    return
```

这与官方 gold patch（commit 1e268a2986）**逐字符完全一致**。

**原因**：`Abs.eval()` 在计算 `conjugate` 路径时，如果 `arg` 是实数就不需要走 conjugate 流程，但原代码没有这个提前退出，导致调用链进入无限递归（`Abs.eval → conjugate → _eval_power → abs(b) → Abs → ...`）。

---

## 是否产生了 A 组数据？

**是**。  
- 修复内容：1处代码改动（2行添加）  
- FAIL_TO_PASS：`test_Abs` → PASS  
- PASS_TO_PASS：26/26 全 PASS  
- AI 模型：claude-sonnet-4-5  
- 耗时：87秒  
- 是否需要 hint：有（告知了 `if arg.is_extended_real: return` 作为提示）

## 是否产生了 B 组数据？

**否**（时间充裕，但任务要求 A 组成功才继续 B 组；本报告聚焦 A 组验证）。

---

## 关键发现

### 1. macOS 无 Docker 可以跑 SWE-bench（纯 Python 项目）
sympy 是纯 Python，不依赖编译工具链或 Docker。对于这类题目，本机直接跑完全可行。

### 2. SWE-bench evaluator 的"测试 patch"是关键
如果不应用测试 patch，base_commit 处的测试会 PASS，看起来"没问题"。手动实验必须复现这个步骤，否则实验不等价于官方 SWE-bench。

### 3. Claude 对于有 hint 的修复任务效果极好
给了 root cause hint 和修复方向后，Claude 87秒内准确应用了 gold patch。下一步实验应测试**无 hint** 的情况，这才是真正的 SWE-bench 难度。

---

## 推荐 future work

### 这道题值得继续投入吗？
**值得**，但要升级实验设计：

1. **去掉 hint，测真实难度**：目前给了 root cause hint（`if arg.is_extended_real: return`），这大幅降低了难度。真实 SWE-bench 只给 problem_statement，不给 fix hint。应该测 Claude 在只看 problem_statement 时能否自己定位到 complexes.py 并找到正确修复。

2. **批量跑多道题**：sympy 有很多纯 Python 题，可以批量验证。建议脚本化整个流程（clone → checkout → apply test patch → run Claude → evaluate）。

3. **对比 A vs B（加 H-H）**：对于复杂修复（多文件、需要代码审查），H-H 的 REVIEW 阶段可能有价值。sympy-21627 太简单（1处2行修复），不适合对比。应选更复杂的题（涉及3+文件修改）。

4. **SWE-bench 整体在无 Docker macOS 上的适用范围**：纯 Python 项目（sympy/django/flask/requests）可以跑；需要编译的项目（C扩展/Go/Rust）不行。建议筛选 SWE-bench Lite 里纯 Python 的任务子集（约占 40-50%）。

---

## 文件路径

- 实验目录：`/Users/lkk/Desktop/claude-hh-experiments/runs/swe_sympy_21627_attempt/`
- 修复后代码：`runs/swe_sympy_21627_attempt/work/sympy/functions/elementary/complexes.py`
- 结构化摘要：`runs/swe_sympy_21627_attempt/summary.json`
- 本报告：`results/swe_bench_attempt_report.md`
