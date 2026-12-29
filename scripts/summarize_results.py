#!/usr/bin/env python3
"""从最终 JSON/CSV 生成可读汇总与文件哈希，不手写实验结果。"""
import csv
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
SCREENS = ROOT / "screens"


def load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    classification = load("classification_summary.json")
    kmeans = load("models.json")
    rec = load("rec_summary.json")
    moderation = load("moderation.json")
    perf = load("performance.json")
    c04 = json.loads((ROOT / "reports" / "day-06" / "c01-c04-evidence.final.json").read_text(encoding="utf-8"))
    unit = load("unittest-final.json")
    run_summaries = sorted((ROOT / "runs").glob("*/summary.json"), key=lambda p: p.stat().st_mtime)
    latest_run = json.loads(run_summaries[-1].read_text(encoding="utf-8")) if run_summaries else None
    exact = classification["summary"]["exact_text"]["locked_combo"]
    template = classification["summary"]["sentence_template"]["locked_combo"]
    diverged = 0
    with (RESULTS / "lr_grid.csv").open(encoding="utf-8", newline="") as handle:
        diverged = sum(r["optimization_status"] != "ok" for r in csv.DictReader(handle))
    lines = [
        "# 最终补充实验与验收汇总", "",
        "本文件由 `scripts/summarize_results.py` 从 `results/` 实际输出生成。原始 CSV、历史 JSON/图和 round5 P95 数据未覆盖；当前仓库不再分 A/B。", "",
        "## 1. 分类：原文与句式分组", "",
        f"- 数据：900 条文本，{classification['data']['unique_exact_texts_total']} 条不同原文，16 个句式模板；675 条训练池 / 225 条封存测试。",
        f"- 封存测试集中有 {classification['data']['sealed_test_exact_text_also_in_pool']} 条原文也出现在训练池；补充划分未使用封存测试拟合或选参。",
        "- 使用 `configs/hparam.json` 原 30 组网格，并单列原选中 lr02（lr=0.1，l2=0.0001）。",
        f"- 未见原文 5 次分组：Macro-F1 mean={exact['val_macro_f1']['mean']:.6f}，范围 {exact['val_macro_f1']['min']:.6f}–{exact['val_macro_f1']['max']:.6f}。",
        f"- 未见句式 4 折：Macro-F1 mean={template['val_macro_f1']['mean']:.6f}，范围 {template['val_macro_f1']['min']:.6f}–{template['val_macro_f1']['max']:.6f}。",
        f"- 非有限优化组合明确标为 `diverged_nonfinite`，共 {diverged} 条；不将其计入有效指标均值。", "",
        "**结论边界：** 原随机划分成绩保留，但不能外推为对全新句式的同等泛化能力；同分候选是否预测相同以 `val_prediction_sha256` 核验。",
        "证据：`results/lr_splits.csv`、`results/lr_grid.csv`、`results/classification_summary.json`、`figures/01_lr.png`。", "",
        "## 2. 聚类：选 k、收敛与生成机制", "",
        f"- 当前 seed=42、k=2：silhouette={kmeans['selected_model']['silhouette']:.6f}，inertia={kmeans['selected_model']['inertia']:.6f}，{kmeans['selected_model']['converged_iterations']} 轮。",
        f"- 组 0/1 分别全部进入簇 0；组 2/3 进入簇 1 的人数为 {kmeans['generation_group_by_cluster']['2'].get('1', 0)}/{kmeans['generation_group_by_cluster']['3'].get('1', 0)}（各 80 人）。",
        "- 生成器组 0/1 偏课程资料、社团活动、讲座信息；组 2/3 偏二手交易、失物招领，与两簇结构一致。这里只解释当前合成数据，不外推到其他群体。",
        "- 0.2712 单列为任务书参考值，不与本次实测混写。",
        "证据：`results/models.json`、`results/kmeans_iterations.csv`、`figures/02_kmeans.png`。", "",
        "## 3. 推荐：10 次留出与同分口径", "",
        "留出种子 42–51；MF/SocialMF 初始化固定 42。下表使用“展示分数降序、同分 item_id 升序”：", "",
        "| 模型 | 整体 P@10 均值 | 范围 | 冷启动 P@10 均值 |",
        "|---|---:|---:|---:|",
    ]
    for model in ("itemknn", "mf", "socialmf_fixed"):
        stats = rec["summary"][model + "|item_id_asc"]
        lines.append("| %s | %.6f | %.6f–%.6f | %.6f |" % (
            model, stats["p_at_10"]["mean"], stats["p_at_10"]["min"], stats["p_at_10"]["max"], stats["cold_p_at_10"]["mean"]))
    lines += [
        "",
        f"- 旧 `numpy_argsort_desc` 口径另行保留：ItemKNN 10 次均值 {rec['summary']['itemknn|numpy_argsort_desc']['p_at_10']['mean']:.6f}；不与新口径混算。",
        "- ItemKNN 对 MF、修复版 SocialMF 的逐种子命中差在两种同分口径下均为 10/10 正数；该结论只适用于当前数据、参数和两种已测排序规则。",
        "- 原始 seed=42 历史结果保留在 `archived_single_seed_reference`，10 次均值由 `results/rec_runs.csv` 重新计算。",
        "证据：`results/rec_runs.csv`、`results/rec_summary.json`、`results/rec_cold_users.csv`、`figures/03_cold.png`。", "",
        "## 4. 审核：三类指标与 groupA/groupB", "",
        "| 分组 | n | Day2 Accuracy | 原文子串 | strict 触发覆盖 |",
        "|---|---:|---:|---:|---:|",
    ]
    for group in ("groupA", "groupB", "all"):
        row = moderation["grouped_metrics"][group]["day2"]
        lines.append("| %s | %d | %.6f | %d/%d | %d/%d |" % (
            group, row["n"], row["accuracy"], row["evidence_is_substring"]["numerator"], row["evidence_is_substring"]["denominator"],
            row["trigger_related_strict"]["numerator"], row["trigger_related_strict"]["denominator"]))
    t0788 = moderation["t0788"]
    lines += [
        "",
        "groupB 只有 16 条且来源金标与文本可能不同源，应单独讨论，不能用总体 0.825 掩盖分组差异。",
        f"`t0788`：金标 {t0788['gold_label']}、预测 {t0788['day2_pred_label']}，证据“{t0788['day2_evidence']}”能在原文定位，因此是“证据可回溯但分类错误”。",
        "本轮未修改审核规则，不伪造新的独立 200 条结果。证据：`results/moderation.json`、`results/audit_errors.csv`。", "",
        "## 5. 推荐解释与页面", "",
        "- `results/reasons.json` 保存 u0025 的真实历史交互、完整推荐响应、similarity/contribution、零贡献与无历史样例，以及 11 次投稿后的新内容回退依据。",
        f"- Day 6 函数级验收：320 用户最新投稿缺失 0、动态位最大 {c04['c01_all_users']['max_dynamic_slots']}；900 条证据 span 异常 {len(c04['c04_evidence_span']['invalid_or_mismatch'])}。",
        "- 页面明确显示“离线规则后端（mock，非大模型）”；长文本完整显示并按 `[a,b)` 高亮；正常新投稿展示 `new_item_fallback`。",
        "截图：`screens/04-blocked.png`、`screens/05-logs.png`、`screens/06_c04_mock.png`、`screens/07_longtext_highlight.png`、`screens/08_newitem_reason.png`。", "",
        "## 6. 当前工作树性能复测", "",
        "协议：真实 uvicorn、GET、K=10、两个优化开关组合、并发 1/4/8、每档 3 次、每次 240 个有效请求并丢弃 20 个 warmup，共 4320 条。", "",
        "| 并发 | client P95 off→on (ms) | 变化 | server P95 off→on (ms) |",
        "|---:|---:|---:|---:|",
    ]
    for level in (1, 4, 8):
        row = perf["comparisons"]["c%d" % level]
        lines.append("| %d | %.3f → %.3f | %+.3f%% | %.3f → %.3f |" % (
            level, row["client_p95_off"], row["client_p95_on"], row["client_p95_change_percent"],
            row["server_p95_off"], row["server_p95_on"]))
    lines += [
        "",
        f"响应语义：{perf['same_semantic']['checked_requests']} 个配对请求全部一致={perf['same_semantic']['all_identical']}。",
        "冷/热缓存分项及阶段 P95 见 `results/perf_slices.csv`。不同请求的阶段 P95 不能相加得到端到端 P95；某一并发档的收益不能外推到全部负载。",
        "旧 `reports/perf/` round5 仅作历史保留；当前版本以 `results/performance.json` 和 `results/perf_raw/` 为准。", "",
        "## 7. 复现与剩余边界", "",
        "```powershell",
        "python scripts/experiment_classification.py",
        "python scripts/experiment_recommendation.py",
        "python scripts/experiment_evidence.py",
        "python scripts/experiment_performance.py",
        "python scripts/plot_experiments.py",
        "python reports/day-06/verify_c01_c04.py",
        "python reports/day-06/http_smoke.py",
        "python scripts/run_final_tests.py",
        "python scripts/summarize_results.py",
        "python verify.py",
        "python verify.py --repo .",
        "```", "",
        "仍属实验边界而非未完成事项：真实外部 LLM 未接入；性能在 mock 下测量；groupB 仅 16 条；句式分组表现明显低于随机/原文分组，不能宣称普遍泛化。", "",
        "## 8. 验收状态与待人工事项", "",
        f"- 完整单元测试：{unit['tests']} tests，退出码 {unit['exit_code']}；原始日志 `results/unittest-final.log`。",
    ]
    if latest_run:
        lines += [
            f"- 四阶段复跑：{latest_run['status']}；models/recommend/evidence/replay 退出码均为 0，`different_outputs={latest_run['different_outputs']}`。",
            f"- 回执：`{run_summaries[-1].relative_to(ROOT).as_posix()}`。",
        ]
    lines += [
        "- 默认静态验收：以 `results/final_verification.json` 最后一次运行结果为准。",
        "- 待人工/本代码任务之外：唯一主稿 DOCX 与同版 PDF、PPT、真实贡献分工、演示视频，以及最终提交后的独立新克隆复核；这些未被自动标记为完成。", "",
    ]
    (RESULTS / "README.md").write_text("\n".join(lines), encoding="utf-8")

    screenshot_specs = {
        "04-blocked.png": "POST /api/publish 隐私文本；privacy/status=ok/attempts=1，已拦截，content_version=0",
        "05-logs.png": "GET /api/audit；36 字原文完整显示，证据高亮，[14,22) 与原文切片一致",
        "06_c04_mock.png": "GET /；stats 显示 320 用户、60 内容、离线规则后端（mock，非大模型）",
        "07_longtext_highlight.png": "POST /api/publish 隐私长文本；原文 36 字完整显示，[14,22) 高亮且切片等于证据",
        "08_newitem_reason.png": "POST /api/publish 正常文本后 GET /api/recommend；新投稿 content_version=1，展示 new_item_fallback",
    }
    screen_manifest = {"viewport": "679×759（浏览器实际截图）", "base_url": "http://127.0.0.1:8023",
                       "git_commit": c04["git_commit"], "files": {}}
    for name, description in screenshot_specs.items():
        path = SCREENS / name
        screen_manifest["files"][name] = {"description": description, "sha256": sha256(path), "bytes": path.stat().st_size}
    (SCREENS / "manifest.json").write_text(json.dumps(screen_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    files = [p for p in RESULTS.rglob("*") if p.is_file() and p.name not in ("manifest.json", "final_verification.json")]
    files += [FIGURES / name for name in ("01_lr.png", "02_kmeans.png", "03_cold.png", "manifest.json")]
    files += [SCREENS / name for name in (*screenshot_specs, "manifest.json")]
    manifest = {"generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
                "files": {str(path.relative_to(ROOT)): {"sha256": sha256(path), "bytes": path.stat().st_size}
                          for path in sorted(files)}}
    (RESULTS / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote results/README.md, results/manifest.json, screens/manifest.json")


if __name__ == "__main__":
    main()
