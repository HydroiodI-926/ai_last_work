# data_variants — 晚间字段修正版（F03）

原 `data/context.csv` 的 `is_weekend` 实际是 `int(hour >= 18)`（晚间标志，`docs/baseline-audit.md` F03 已确认）。
`docs/schema.md` §7 冻结了 `data/*.csv`，**原文件一字不改**；这里**另存**一份修正版，供实验参考。

## `context_evening.csv`

| 列 | 含义 |
| --- | --- |
| `user_id` | 与 `data/context.csv` 同序同值 |
| `item_id` | 同上 |
| `hour` | 同上 |
| `device` | 同上 |
| `is_evening` | `int(hour >= 18)` — 原 `is_weekend` 列的真身、位置改名 |
| `is_weekend_true` | `int(datetime(ts).weekday() >= 5)` — 由对齐的 `data/interactions.csv` 的 `ts` 现算（0=Mon .. 6=Sun） |
| `weekday` | `datetime(ts).weekday()` 的 0–6 整数 |

- 行数 5290，与 `data/context.csv` 逐行同序（`(user_id,item_id,hour,device)` 逐行相等）。
- `is_evening` 为 1 的 1333 条（= 原 `is_weekend`）；`is_weekend_true` 为 1 的 1481 条。差 148。
- sha256 = `68b898f721368884cbc3fdb04d41bb886c324245eb35b4981f0326d0e712c2c0`，141216 字节。
- 派生方式（确定性，无随机）：读 `data/context.csv` + `data/interactions.csv`（逐行对齐），
  `weekday = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").weekday()`。
- **不覆盖** 原 `data/context.csv`：其 sha256 仍为
  `67708ff7f4120ab428987fe3d02fad854794716631f2e0b43dbcf677c5cf4196`，未变。
- 未改 `docs/schema.md`；引用本变体时请注明是`data_variants` 的另存版，不是冻结原快照。
