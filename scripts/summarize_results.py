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


def replay_lines(summary):
    stages = summary["stages"]
    codes = "、".join(f"{stage}={run['exit_code']}" for stage, run in stages.items())
    comparison = stages.get("replay")
    differences = ("未执行重复输出比较" if comparison is None else
                   f"重复输出差异 {comparison['different_outputs']}")
    return [f"- 最近一次复跑报告 {summary['status']}，实际退出码 {codes}。{differences}。"]


def audit_lines():
    archive = ROOT / "reports/llm/day-06-spark/analysis.json"
    lines = []
    if archive.is_file():
        groups = json.loads(archive.read_text(encoding="utf-8"))["groups"]["all"]
        lines.append(f"- Spark 历史归档共 {groups['system_all']['n']} 条，"
                     f"成功 {groups['real_ok_only']['n']} 条，降级 {groups['degraded_only']['n']} 条。"
                     "本汇总读取历史分析文件，未调用外部模型。")
    course = ROOT / "reports/llm/course_check.json"
    if course.is_file():
        group = json.loads(course.read_text(encoding="utf-8"))["scores"]["first_200"]
        lines.append(f"- 固定原标对照为 {group['n']} 条，首轮 A 命中 {group['A']['correct']} 条，"
                     f"正式 N 命中 {group['N']['correct']} 条。该批用于回归。")
    extension = ROOT / "reports/llm/audit_generalization.json"
    if extension.is_file():
        scores = json.loads(extension.read_text(encoding="utf-8"))["scores"]
        for key, title in (("original", "新增模拟消息"), ("contrasts", "成对语境单句")):
            group = scores[key]
            lines.append(f"- {title}共 {group['n']} 条，"
                         f"课程 N 判对 {group['N']['correct']} 条，扩展 D 判对 {group['D']['correct']} 条。")
    return lines


def main():
    classification = load("classification_summary.json")
    kmeans = load("models.json")
    rec = load("rec_summary.json")
    moderation = load("moderation.json")
    perf = load("performance.json")
    c04 = json.loads((ROOT / "reports" / "day-06" / "c01-c04-evidence.final.json").read_text(encoding="utf-8"))
    unit = load("unittest-final.json")
    run_summaries = sorted((ROOT / "runs").glob("*/summary.json"))
    latest_run = json.loads(run_summaries[-1].read_text(encoding="utf-8")) if run_summaries else None
    exact = classification["summary"]["exact_text"]["locked_combo"]
    template = classification["summary"]["sentence_template"]["locked_combo"]
    data = classification["data"]
    c01, spans = c04["c01_all_users"], c04["c04_evidence_span"]
    groups = kmeans["generation_group_by_cluster"]
    protocol = perf["protocol"]
    with (RESULTS / "lr_grid.csv").open(encoding="utf-8", newline="") as handle:
        diverged = sum(r["optimization_status"] != "ok" for r in csv.DictReader(handle))
    lines = [
        "# 最终补充实验与验收汇总", "",
        "本文件由 `scripts/summarize_results.py` 汇总仓库内已保存的结果。"
        "历史归档和最近一次复跑可能来自不同版本。", "",
        "## 1. 分类：原文与句式分组", "",
        f"- {data['rows']} 条文本，{data['unique_exact_texts_total']} 条不同原文，{data['unique_sentence_templates']} 个句式模板。"
        f"训练池 {data['pool_n']} 条，封存测试 {data['sealed_test_n']} 条。",
        f"- 封存测试集中有 {data['sealed_test_exact_text_also_in_pool']} 条原文也出现在训练池。"
        f"封存测试用于拟合或选参的记录值为 {data['sealed_test_used_for_fit_or_selection']}。",
        "- 使用 `configs/hparam.json` 原 30 组网格，并单列原选中 lr02（lr=0.1，l2=0.0001）。",
        f"- 未见原文 5 次分组：Macro-F1 mean={exact['val_macro_f1']['mean']:.6f}，范围 {exact['val_macro_f1']['min']:.6f}–{exact['val_macro_f1']['max']:.6f}。",
        f"- 未见句式 4 折：Macro-F1 mean={template['val_macro_f1']['mean']:.6f}，范围 {template['val_macro_f1']['min']:.6f}–{template['val_macro_f1']['max']:.6f}。",
        f"- 非有限优化组合明确标为 `diverged_nonfinite`，共 {diverged} 条；不将其计入有效指标均值。", "",
        "**结论边界：** 原随机划分成绩保留，但不能外推为对全新句式的同等泛化能力；同分候选是否预测相同以 `val_prediction_sha256` 核验。",
        "证据：`results/lr_splits.csv`、`results/lr_grid.csv`、`results/classification_summary.json`、`figures/01_lr.png`。", "",
        "## 2. 聚类：选 k、收敛与生成机制", "",
        f"- 当前 seed=42、k=2：silhouette={kmeans['selected_model']['silhouette']:.6f}，inertia={kmeans['selected_model']['inertia']:.6f}，{kmeans['selected_model']['converged_iterations']} 轮。",
        *[f"- 生成组 {g} 进入簇 0 和簇 1 的人数分别为 {counts.get('0', 0)} 和 {counts.get('1', 0)}。"
          for g, counts in groups.items()],
        *[f"- 组 {g} 互动占比最高的两类为{'、'.join(sorted(profile, key=profile.get, reverse=True)[:2])}。"
          for g, profile in kmeans["generation_category_profile"].items()],
        "- 0.2712 单列为任务书参考值，不与本次实测混写。",
        "证据：`results/models.json`、`results/kmeans_iterations.csv`、`figures/02_kmeans.png`。", "",
        "## 3. 推荐：10 次留出与同分口径", "",
        "留出种子 42–51，MF/SocialMF 初始化固定 42。下表按未舍入分降序，同分按 item_id 升序。"
        "网页按四位小数排序。历史单次冷启动对照保留 NumPy argsort 的降序结果。", "",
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
        *[f"- {name} 中，ItemKNN 命中更多的划分占 {sum(d > 0 for d in diffs.values())}/{len(diffs)}。"
          for name, result in rec["pairwise_hit_comparison"].items()
          for diffs in [result["hit_differences_by_seed"]]],
        "- 原始 seed=42 历史结果保留在 `archived_single_seed_reference`，10 次均值由 `results/rec_runs.csv` 重新计算。",
        "证据：`results/rec_runs.csv`、`results/rec_summary.json`、`results/rec_cold_users.csv`、`figures/03_cold.png`。", "",
        "## 4. 历史审核与补充实验", "",
        "下表按 Day 3 存档重算 Day 2 规则。原文触发检查沿用当时判据。", "",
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
        "groupB 在生成时换用了其他类别的句式，保留了原标签。",
        f"`t0788` 原标 {t0788['gold_label']}，预测 {t0788['day2_pred_label']}，"
        f"证据为“{t0788['day2_evidence']}”。证据可定位与分类正确分开计算。",
        "历史分组见 `results/moderation.json` 和 `results/audit_errors.csv`。",
        *audit_lines(), "",
        "## 5. 推荐解释与页面", "",
        "- `results/reasons.json` 保存模拟用户 u0025 的历史交互、推荐响应、来源贡献和新帖展示依据。",
        f"- 基点 `{c04['git_commit']}` 的函数级验收覆盖 {c01['users']} 用户，最新投稿缺失 {len(c01['missing_latest'])} 人，"
        f"动态位最大 {c01['max_dynamic_slots']}。{spans['texts']} 条消息中有 {spans['with_evidence']} 条含证据，"
        f"位置异常 {len(spans['invalid_or_mismatch'])} 条。",
        "screens/ 存放历史界面截图。当前交互与高亮效果另用浏览器检查。", "",
        "## 6. 推荐接口压测记录", "",
        f"记录的提交基点为 `{perf['git_commit']}`，另按源码摘要核实实际工作树。"
        f"本次按 {protocol['method']} {protocol['path']} 测试，K={protocol['k']}，"
        f"并发档 {protocol['levels']}，每档重复 {protocol['repeats']} 次，每次预热 {protocol['warmup']} 条。"
        f"各进程共记录 {sum(r['records'] for r in perf['runs'])} 条。", "",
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
        f"配对请求共 {perf['same_semantic']['checked_requests']} 组，记录到 {len(perf['same_semantic']['mismatches'])} 组差异。",
        "冷/热缓存分项及阶段 P95 见 `results/perf_slices.csv`。不同请求的阶段 P95 不能相加得到端到端 P95；某一并发档的收益不能外推到全部负载。",
        "旧 `reports/perf/` round5 仅作历史保留；当前版本以 `results/performance.json` 和 `results/perf_raw/` 为准。", "",
        "## 7. 复现与剩余边界", "",
        "以下命令会刷新输出，请在独立副本中执行。", "",
        "```powershell",
        "$env:LLM_BACKEND = 'mock'",
        "python scripts/experiment_classification.py",
        "python scripts/experiment_recommendation.py",
        "python scripts/experiment_evidence.py",
        "python scripts/experiment_performance.py",
        "python scripts/plot_experiments.py",
        "python scripts/run_final_tests.py",
        "python verify.py --repo .",
        "python verify.py",
        "python scripts/summarize_results.py",
        "```", "",
        "性能在 mock 下测量，只覆盖单条推荐接口。外部审核历史实测与本地离线判定分别记录。", "",
        "## 8. 验收状态与待人工事项", "",
        f"- 完整单元测试：{unit['tests']} tests，退出码 {unit['exit_code']}；原始日志 `results/unittest-final.log`。",
    ]
    if latest_run:
        lines += [
            *replay_lines(latest_run),
            f"- 回执：`{run_summaries[-1].relative_to(ROOT).as_posix()}`。",
        ]
    lines += [
        "- 默认静态验收：以 `results/final_verification.json` 最后一次运行结果为准。",
        "- 分工、贡献占比、报告 PDF、答辩 PPT、演示视频与最终仓库仍需人工核对。", "",
    ]
    (RESULTS / "README.md").write_text("\n".join(lines), encoding="utf-8")

    # 保留截图当时的提交和视口，不能把历史图片重新归到本次 C04 的版本。
    files = [p for p in RESULTS.rglob("*") if p.is_file() and p.name not in ("manifest.json", "final_verification.json")]
    # 只索引正式测量文件。重复的工作副本、逐次摘要和嵌入 performance.json 的元数据不计入。
    files = [p for p in files if not p.relative_to(RESULTS).as_posix().startswith(
        ("perf_raw/_work/", "perf_raw/run_summaries/", "perf_raw/run_metadata.json"))]
    files += [FIGURES / name for name in ("01_lr.png", "02_kmeans.png", "03_cold.png", "manifest.json")]
    files += sorted(SCREENS.glob("*.png")) + [SCREENS / "manifest.json"]
    manifest = {"generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
                "files": {str(path.relative_to(ROOT)): {"sha256": sha256(path), "bytes": path.stat().st_size}
                          for path in sorted(files)}}
    (RESULTS / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote results/README.md, results/manifest.json")


if __name__ == "__main__":
    main()
