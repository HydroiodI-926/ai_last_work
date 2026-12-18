# Day 3 / 3.2–3.3 — 推荐复跑与 F07 受控对照（`reports/rec/`）

入口：`scripts/eval_recommend.py --data data --out reports/rec`（cwd=`ai_last_work-A`，exit 0）。
测试：`python -m unittest discover -s tests -p "test_recommendation.py" -v` → `Ran 9 tests ... OK`。

| 文件 | 内容 |
| --- | --- |
| `protocol.md` / `../configs/rec_protocol.json` | 冻结评估协议（划分、候选谓词、排序、P@10 公式、分母、种子、参数） |
| `comparison.md` / `comparison.json` | 3.2 三列对照：任务书 / 随包报告 / 本轮实测 |
| `eval_summary.json` | 全部实测：split_check、baselines_original、variants、original_module sha |
| `split_check.json` | 留出复现核验（4320/970/317/20/17 + holdout index sha 与 Day1 相等） |
| `per_user.csv` | 3.2 原版模型逐用户（320×3=960 行）：hits_at_10、p_at_10_user、top10_item_ids |
| `variants/summary.csv` | 3.3 五个变体逐行（含 alpha/latent_k/epochs/seed/sec） |
| `variants/per_user.csv` | 3.3 五个变体逐用户（5×320=1600 行） |
| `variants/details.json` | 变体定义 + 指标 |
| `variants/summary.md` | F07 双用户算例 + 受控对照的读法（含待验证原因） |
| `original/recommend_original.py` | 原版 `campus_llm_app/ml/recommend.py` 的 frozen copy（sha `e2a66acd…`） |
| `logs/eval_recommend_stdout.txt` | `eval_recommend.py` 的 stdout（exit 0） |
| `logs/f07_prefix_fail.txt` / `f07_postfix_pass.txt` | F07 回归 先红（exit 1）→ 后绿（exit 0）原文 |
| `logs/unittest_recommendation_full.txt` | `test_recommendation.py` 全量输出（9 tests OK） |
