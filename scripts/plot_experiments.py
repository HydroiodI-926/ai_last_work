#!/usr/bin/env python3
"""只读取 results/ 的真实输出绘图；不重算、不修改任何实验数值。"""
import csv
import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"


def read_csv(name):
    with (RESULTS / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def classification_figure():
    summary = json.loads((RESULTS / "classification_summary.json").read_text(encoding="utf-8"))
    curves = read_csv("lr_curves.csv")
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(13, 5.2))
    protocols = [("exact_text", "未见原文\n（5 次划分）"),
                 ("sentence_template", "未见句式\n（4 折交叉验证）")]
    means = [summary["summary"][p]["locked_combo"]["val_macro_f1"]["mean"] for p, _ in protocols]
    mins = [summary["summary"][p]["locked_combo"]["val_macro_f1"]["min"] for p, _ in protocols]
    maxs = [summary["summary"][p]["locked_combo"]["val_macro_f1"]["max"] for p, _ in protocols]
    errors = np.array([np.array(means) - mins, np.array(maxs) - means])
    bars = ax0.bar([label for _, label in protocols], means, yerr=errors, capsize=6,
                   color=["#4c8dff", "#f5a524"], width=0.58)
    ax0.set_ylim(0, 1.02)
    ax0.set_ylabel("验证集 Macro-F1（lr=0.1，l2=0.0001）")
    ax0.set_title("675 条训练池内的分组验证")
    ax0.grid(axis="y", alpha=0.2)
    for bar, value in zip(bars, means):
        ax0.text(bar.get_x() + bar.get_width() / 2, value + 0.025, f"{value:.4f}", ha="center")
    split_order = ["exact-seed-20261217", "template-fold-0", "template-fold-1", "template-fold-2", "template-fold-3"]
    split_labels = {"exact-seed-20261217": "原文划分（种子 20261217）",
                    "template-fold-0": "句式第 0 折", "template-fold-1": "句式第 1 折",
                    "template-fold-2": "句式第 2 折", "template-fold-3": "句式第 3 折"}
    for split_id in split_order:
        subset = [r for r in curves if r["split_id"] == split_id]
        ax1.plot([int(r["epoch"]) for r in subset], [float(r["fit_loss"]) for r in subset], label=split_labels[split_id])
    ax1.set_xlabel("训练轮次")
    ax1.set_ylabel("训练损失")
    ax1.set_title("固定训练轮数的优化曲线")
    ax1.grid(alpha=0.2)
    ax1.legend(fontsize=8)
    fig.suptitle("逻辑回归：原文重复与句式泛化检验")
    fig.text(0.01, 0.01, "封存的 225 条测试集未参与拟合或参数选择。", fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(FIGURES / "01_lr.png", dpi=200)
    plt.close(fig)


def kmeans_figure():
    models = json.loads((RESULTS / "models.json").read_text(encoding="utf-8"))
    iterations = read_csv("kmeans_iterations.csv")
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    for seed in (42, 43, 44):
        rows = [r for r in models["k_search"] if r["seed"] == seed]
        axes[0, 0].plot([r["k"] for r in rows], [r["silhouette"] for r in rows], marker="o", label=f"种子 {seed}")
        axes[0, 1].plot([r["k"] for r in rows], [r["inertia"] for r in rows], marker="o", label=f"种子 {seed}")
    axes[0, 0].set_title("k 值选择：轮廓系数")
    axes[0, 1].set_title("k 值选择：簇内平方和")
    for ax in axes[0]:
        ax.set_xlabel("聚类数 k")
        ax.grid(alpha=0.2)
        ax.legend()
    for seed in (42, 43, 44):
        rows = [r for r in iterations if int(r["seed"]) == seed]
        axes[1, 0].plot([int(r["iter"]) for r in rows], [float(r["inertia"]) for r in rows], marker="o", label=f"种子 {seed}")
    axes[1, 0].set_title("k=2 的逐轮收敛过程")
    axes[1, 0].set_xlabel("迭代轮次")
    axes[1, 0].set_ylabel("簇内平方和")
    axes[1, 0].grid(alpha=0.2)
    axes[1, 0].legend()
    groups = ["0", "1", "2", "3"]
    cluster0 = [models["generation_group_by_cluster"][g].get("0", 0) for g in groups]
    cluster1 = [models["generation_group_by_cluster"][g].get("1", 0) for g in groups]
    axes[1, 1].bar(groups, cluster0, label="簇 0", color="#4c8dff")
    axes[1, 1].bar(groups, cluster1, bottom=cluster0, label="簇 1", color="#f5a524")
    axes[1, 1].set_title("生成群组与 k=2 聚类结果对应关系")
    axes[1, 1].set_xlabel("生成器群组编号")
    axes[1, 1].set_ylabel("用户数")
    axes[1, 1].legend()
    fig.suptitle("K-Means 选 k、收敛过程与生成机制证据")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(FIGURES / "02_kmeans.png", dpi=200)
    plt.close(fig)


def recommendation_figure():
    summary = json.loads((RESULTS / "rec_summary.json").read_text(encoding="utf-8"))["summary"]
    runs = read_csv("rec_runs.csv")
    models = ["itemknn", "mf", "socialmf_fixed"]
    display_labels = {"itemknn": "ItemKNN", "mf": "MF", "socialmf_fixed": "SocialMF（修复版）"}
    tie_rule = "item_id_asc"
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(13, 5.4))
    x = np.arange(len(models))
    overall = [summary[f"{m}|{tie_rule}"]["p_at_10"]["mean"] for m in models]
    cold = [summary[f"{m}|{tie_rule}"]["cold_p_at_10"]["mean"] for m in models]
    width = 0.36
    ax0.bar(x - width / 2, overall, width, label="全部用户 P@10", color="#4c8dff")
    ax0.bar(x + width / 2, cold, width, label="冷启动用户 P@10", color="#f5a524")
    ax0.set_xticks(x, [display_labels[m] for m in models])
    ax0.set_ylim(0, max(overall) * 1.25)
    ax0.set_title("10 次留出划分的平均结果（初始化种子=42）")
    ax0.grid(axis="y", alpha=0.2)
    ax0.legend()
    for model in models:
        values = [float(r["p_at_10"]) for r in runs if r["model"] == model and r["tie_rule"] == tie_rule]
        ax1.plot(list(range(42, 52)), values, marker="o", label=display_labels[model])
    ax1.set_xticks(list(range(42, 52)))
    ax1.set_xlabel("留出划分种子")
    ax1.set_ylabel("P@10")
    ax1.set_title("不同留一种子下的变化（同分时按 item_id 升序）")
    ax1.grid(alpha=0.2)
    ax1.legend()
    fig.suptitle("推荐稳定性与冷启动实验结果")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIGURES / "03_cold.png", dpi=200)
    plt.close(fig)


def main():
    FIGURES.mkdir(exist_ok=True)
    classification_figure()
    kmeans_figure()
    recommendation_figure()
    inputs = ["classification_summary.json", "lr_grid.csv", "lr_splits.csv", "lr_curves.csv",
              "models.json", "kmeans_iterations.csv", "rec_runs.csv", "rec_summary.json", "rec_cold_users.csv"]
    manifest = {"git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
                "matplotlib": matplotlib.__version__, "figures": {}, "inputs_sha256": {}}
    for name in ("01_lr.png", "02_kmeans.png", "03_cold.png"):
        manifest["figures"][name] = {"sha256": sha256(FIGURES / name), "bytes": (FIGURES / name).stat().st_size}
    for name in inputs:
        manifest["inputs_sha256"][name] = sha256(RESULTS / name)
    (FIGURES / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest["figures"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
