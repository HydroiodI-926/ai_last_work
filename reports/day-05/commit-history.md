# Day 5 · 5.5 提交历史统计与核对

日期：2026-12-20 · 统计人：主 Agent（数据来自 `git log`，可复跑）· 状态：**未达 40 次要求，如实记录**

## 1. 统计口径

- 统计命令（cwd = `E:\pyproject\ai_last_work\ai_last_work-B`，含两条 feat 分支全部提交）：
  ```powershell
  git log --no-merges --format='%h|%an|%ad|%s' --date=format:'%Y-%m-%d %H:%M' HEAD
  git log --no-merges --format='%an' HEAD | Group-Object | Select-Object Name,Count
  git shortlog -sn HEAD
  ```
- 「真实工作提交」= 非 merge 提交（merge 提交由 PR 产生，不计入两人的工作提交）。
- 「交错」= 相邻两次提交作者不同。

## 2. 当前统计（截至 `97201aa` / `6100f43`，Day 4 已推送未合并）

| 指标 | 数值 |
| --- | ---: |
| 非 merge 真实工作提交 | **24**（B 侧分支视角，含 A 的 12） |
| A 侧分支（`feat/ml`）非 merge | **21**（A 16 / B 5） |
| `HydroiodI-926` | 12（B 分支视角）/ 16（A 分支视角） |
| `CooperseaMeteor` | 12（B 分支视角）/ 5（A 分支视角） |
| 合并 PR #8/#9 后 `origin/main` 含 merge 总提交 | 约 **37** |
| **要求** | **≥ 40 次两人账号交错提交** |
| **差距** | 非 merge 差 **16**；含 merge 差 **约 3** |

> 两个视角差异原因：A 分支在 PR #6 后从 main 分出，不含 B 分支 Day3 的 3 个提交；B 分支同理不含 A 的 Day3 的 4 个。合并到 main 后取并集才是完整历史（非 merge 28 条，`reports/day-04/commit-plan.md` §9 已记）。

## 3. 交错情况（按时间倒序，连续同作者段）

```
CooperseaMeteor x7   ← Day4 B 侧 7 连发（2026-12-20 00:03–00:04）
HydroiodI-926   x2
CooperseaMeteor x1
HydroiodI-926   x1
CooperseaMeteor x1
HydroiodI-926   x1
CooperseaMeteor x1
HydroiodI-926   x3
CooperseaMeteor x1
HydroiodI-926   x2
CooperseaMeteor x1
HydroiodI-926   x3
```

- **Day 2/3 交错良好**（A/B 交替，1–3 连发）。
- **Day 4 出现 B 侧 7 连发**：原因是主 Agent 代为执行时按「A1→B1→A2→B2→A3→B3→A4→B4…」顺序提交，但 PowerShell 逐条执行的时序让 B 的 7 条集中在最后 40 秒；**实际内容真实、时间戳真实**，只是密集。
- **Day 1** 只有 1 次提交（`33cd7ed` 第一次提交），**Day 2** 8 次、**Day 3** 8 次、**Day 4** 4 次（A 侧）/ 7 次（B 侧）。

## 4. 每日提交数

| 日期 | 提交数 | 备注 |
| --- | ---: | --- |
| 12-16 | 1 | Day 1（基线审计阶段，`33cd7ed`） |
| 12-17 | 8 | Day 2（A 5 / B 3） |
| 12-18 | 8 | Day 3（A 4 / B 3，含 1 次 revert） |
| 12-20 | 4（A）+ 7（B） | Day 4（11 条，已推送） |

## 5. 分支

| 分支 | 状态 |
| --- | --- |
| `main` | `1f9a689`（Day 3 合并后；Day 4 的 PR #8/#9 待合并） |
| `feat/ml` | `6100f43`（Day 4 A 侧 4 次提交，已推送） |
| `feat/app` | `97201aa`（Day 4 B 侧 7 次提交，已推送） |
| `chore/gitignore` | `7f0d0e1`（已合并） |
| `revert-3-feat/app` | `5be4c83`（历史 revert，已合并） |
| `revert-4-revert-3-feat/app` | `e0ecadf`（revert the revert，已合并） |

## 6. 提交信息有效性

抽查 21 条（A 分支视角）提交标题，**21/21 符合规范**：

| 前缀模式 | 条数 |
| --- | ---: |
| `dayN(ml):` / `dayN(app):` | 18 |
| `chore:` | 1 |
| `Revert "..."` | 2 |

每条提交正文（`-F` 文件方式）均含要点列表，非空泛描述。

## 7. 仓库地址

- GitHub：`https://github.com/HydroiodI-926/ai_last_work`
- 远端分支：`main`、`feat/ml`、`feat/app`、`chore/gitignore`、`revert-3-feat/app`、`revert-4-revert-3-feat/app`
- PR：#1–#9（#1–#7 已合并，#8/#9 待合并）

## 8. 结论与建议（如实）

1. **未达 40 次**：合并 PR #8/#9 后含 merge 约 37 条、非 merge 28 条，**均不足 40**。
2. **Day 5 可补**：本轮 5.1–5.5 的真实工作（干净复跑、数字核对、报告、PPT、视频、复现记录）可按小提交继续补 6–12 次，补到 40 条含 merge / 34 条非 merge 是可行的，且每次都有真实内容。
3. **不得凑数**：不制造空提交、不重复提交同一内容、不改历史时间戳。
4. **Day 4 的 B 侧 7 连发**是代执行时序造成的密集，内容真实；若人工在意「交错观感」，可在 Day 5 严格按 A/B 交替节奏提交。

## 9. 复跑命令

```powershell
cd E:\pyproject\ai_last_work\ai_last_work-B
git log --no-merges --format='%h|%an|%ad|%s' --date=format:'%Y-%m-%d %H:%M' HEAD
git log --no-merges --format='%an' HEAD | Group-Object | Select-Object Name,Count
git shortlog -sn HEAD
git branch -a
git -c http.sslBackend=openssl ls-remote origin "refs/heads/*" "refs/pull/*"
```
