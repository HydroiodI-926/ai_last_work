"""报告附加复核。默认输出 JSON，--check 对照本目录的 evidence.json。
--plots 在指定目录中重画报告中的定量实验图，依赖 requirements-experiments.txt。
从项目根目录运行 python -B reports/report_checks/reproduce.py --check
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml"))
sys.path.insert(0, str(ROOT / "scripts"))
import data
import recommend
import supervised
import train
from check_audit_disagreements import INTENT, normalize_template, baseline_decision
from llm_client import generalized_decision


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


def rows(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def classification(texts):
    # 沿用原版的划分和先建词表方式，分类器横向比较仅作复核。
    split = read("reports/hparam/lr/split.json")
    pool, test = data.train_test_split(list(range(len(texts))), 0.25, seed=7)
    fit, val = data.train_test_split(pool, 0.2, seed=20261217)
    for key, ids in [("train_pool_idx", pool), ("test_idx", test), ("fit_idx", fit), ("val_idx", val)]:
        if split[key] != ids:
            raise ValueError("划分不一致 " + key)
    x, y, vocab, classes = data.build_text_matrix(texts, fit_indices=pool)
    counts = [int((x[k].sum(axis=0) > 0).sum()) for k in (pool, fit)]
    metrics = {}
    by_source = {}
    for name, model in [
        ("lr02", supervised.LogisticRegression(lr=0.1, l2=0.0001, epochs=400)),
        ("knn3", supervised.KNN(k=3)), ("knn5", supervised.KNN(k=5)),
        ("nb", supervised.GaussianNB()), ("tree6", supervised.DecisionTree(max_depth=6))
    ]:
        xx = x.astype(np.float64) if name == "lr02" else x
        pred = model.fit(xx[pool], y[pool]).predict(xx[test])
        metrics[name] = train.metrics(y[test], pred)
        if name == "lr02":
            # 标签来源只用于预测结束后的分组统计，不参与模型拟合与选参。
            for idx, label in zip(test, pred):
                row = texts[idx]
                group = by_source.setdefault(row["label_source"], {
                    "n": 0, "matches_csv": 0, "matches_template": 0, "mismatched_ids": []
                })
                group["n"] += 1
                prediction = classes[int(label)]
                group["matches_template"] += int(prediction == INTENT[normalize_template(row["text"])])
                if prediction == row["label"]:
                    group["matches_csv"] += 1
                else:
                    group["mismatched_ids"].append(row["text_id"])

    # 不接触测试集标签做超参选择。对并列组比较逐项预测和剔除正则项后的损失。
    x, y, _, _ = data.build_text_matrix(texts, fit_indices=fit)
    x = x.astype(np.float64)
    grid = rows("reports/hparam/lr/search_log.csv")
    top = max(float(r["val_macro_f1"]) for r in grid)
    predictions, losses = set(), {}
    for row in grid:
        if float(row["val_macro_f1"]) != top:
            continue
        model = supervised.LogisticRegression(lr=float(row["lr"]), l2=float(row["l2"]),
                                              epochs=int(row["epochs"])).fit(x[fit], y[fit])
        if abs(model.loss(x[val], y[val]) - float(row["val_loss"])) > 1e-6:
            raise ValueError("验证损失不匹配 " + row["combo_id"])
        predictions.add(tuple(model.predict(x[val])))
        probabilities = model.predict_proba(x[val])[np.arange(len(val)), y[val]]
        losses[row["combo_id"]] = round(float(-np.log(probabilities + 1e-12).mean()), 6)
    return {"seeds": [7, 20261217], "vocabulary_all_pool_fit": [len({c for r in texts for c in r["text"]}), *counts],
            "same_test_225": metrics, "top_ties": len(losses),
            "unique_validation_predictions": len(predictions),
            "best_ce_among_ties": min(losses, key=losses.get), "validation_ce": losses,
            "test_by_label_source": by_source}


def recommendation(d):
    users, items = d["users"], d["items"]
    r = data.build_matrix(d["inter"], len(users), len(items))
    a, b = train._leave_out(r, ratio=0.2, seed=42)
    cold = np.flatnonzero(a.sum(axis=1) < 3)
    w = np.zeros((len(users), len(users)), dtype=np.float32)
    for i, j, weight in data.social_edges(d["social"], len(users)):
        w[i, j] = w[j, i] = weight
    groups = np.array([u["group_id"] for u in users])
    # 以冷启动用户为起点，若一条边的两端都属于这组，则按两个方向计数。
    adjacent = w[cold] > 0
    same = groups[cold, None] == groups[None, :]
    model = recommend.SocialMF(k=16, epochs=40, alpha=0.6, seed=42, objective="positive").fit(a, w)
    q = model.Q_ / np.linalg.norm(model.Q_, axis=1, keepdims=True)
    cosine = (q @ q.T)[np.triu_indices(len(items), k=1)]
    truth = b[cold].sum(axis=1)
    basis = read("results/reasons.json")["response"][0]
    idx = {v["item_id"]: i for i, v in enumerate(items)}
    x, y = r[:, idx["i0002"]], r[:, idx["i0007"]]
    requested = read("reports/perf/requests.json")["measure_users"]
    small = {uid: int(len(items) - r[int(uid[1:]) - 1].sum()) for uid in requested}
    return {"split_seed": 42, "init_seed": 42, "epochs": 40, "alpha": 0.6,
            "cold_users": len(cold), "test_positives": int(truth.sum()),
            "test_positives_per_person": sorted(map(int, truth)),
            "p10_ceiling": int(np.minimum(truth, 10).sum()) / (10 * len(cold)),
            "cold_degrees": sorted(map(int, adjacent.sum(axis=1))),
            "cold_neighbor_incidents": int(adjacent.sum()), "same_group": int((same & adjacent).sum()),
            "mean_pairwise_item_cosine": round(float(np.mean(cosine)), 6),
            "i0002_i0007_counts_and_overlap": [int(x.sum()), int(y.sum()), int(x @ y)],
            "first_item": basis["item_id"], "contributors": len(basis["reason_basis"]),
            "sum_contribution": round(sum(v["contribution"] for v in basis["reason_basis"]), 4),
            "measured_users_under_10_candidates": {k: v for k, v in small.items() if v < 10}}


def paired_moderation(texts, spark):
    """核对固定消息，配对统计模型响应通过校验的子集与回退子集。"""
    rules = read("reports/llm/day-06-mock/per_sample.json")
    source = {r["text_id"]: r for r in texts[:200]}
    if len(source) != 200:
        raise ValueError("固定样本中有缺漏或重复编号")
    for samples in (rules, spark):
        if len(samples) != len(source) or {r["text_id"] for r in samples} != source.keys():
            raise ValueError("审核对照的消息编号不一致")
        for row in samples:
            ref = source[row["text_id"]]
            if (row["text"], row["gold"]) != (ref["text"], ref["label"]):
                raise ValueError("原文或标签不一致 " + row["text_id"])
    keyword = {r["text_id"]: r["pred"] for r in rules}
    pairs = {}
    for record in spark:
        state = record["status"]
        if state not in ("ok", "degraded"):
            raise ValueError("未识别的审核状态")
        group = pairs.setdefault(state, {"n": 0, "keyword_correct": 0, "system_correct": 0,
                                         "same_prediction": 0, "gold_ad": 0, "ad_correct": 0})
        first = keyword[record["text_id"]]
        second, gold = record["pred"], record["gold"]
        group["n"] += 1
        group["keyword_correct"] += int(first == gold)
        group["system_correct"] += int(second == gold)
        group["same_prediction"] += int(first == second)
        group["gold_ad"] += int(gold == "ad")
        group["ad_correct"] += int(gold == second == "ad")
    return pairs


def audit(texts):
    comparison = {}
    for group in ("groupA", "groupB"):
        part = [r for r in texts[:200] if r["label_source"] == group]
        intent = [INTENT[normalize_template(r["text"])] for r in part]
        comparison[group] = {"n": len(part)}
        for name, method in [("A", baseline_decision), ("N", generalized_decision)]:
            pred = [method(r["text"])[0] for r in part]
            comparison[group][name] = {
                "original_label": sum(r["label"] == p for r, p in zip(part, pred)),
                "template_intent": sum(t == p for t, p in zip(intent, pred)),
            }
    spark = read("reports/llm/day-06-spark/per_sample.json")
    return {"first_200": comparison, "paired_by_status": paired_moderation(texts, spark), "spark": {
        "ok_normal_with_evidence": sum(r["status"] == "ok" and r["pred"] == "normal"
                                       and bool(r["evidence"]) for r in spark),
        "ok_risk": sum(r["status"] == "ok" and r["pred"] != "normal" for r in spark),
        "degraded_risk": sum(r["status"] == "degraded" and r["pred"] != "normal" for r in spark),
        "degraded_empty": sum(r["status"] == "degraded" and not r["evidence"] for r in spark),
    }}


def plot(dest):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dest.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "SimHei"]
    plt.rcParams["axes.unicode_minus"] = False
    ink, blue, green = "#122745", "#1A41B5", "#00765C"

    def axis(ax, title):
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.set_title(title, loc="left", color=ink, fontsize=14, weight="bold", pad=9)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=11, colors=ink)
        ax.grid(axis="y", color="#DFE4EF", lw=0.8)

    def finish(fig, name):
        fig.savefig(dest / name, dpi=216, bbox_inches="tight", pad_inches=0.04)
        plt.close(fig)

    # 从同一批归档数据重画报告中用于比较的图，保持实验和绘图分离。
    summaries = rows("reports/hparam/kmeans/summary_by_k.csv")
    iters = rows("results/kmeans_iterations.csv")
    groups = read("results/models.json")["generation_group_by_cluster"]
    candidates = [int(row["k"]) for row in summaries]
    fig, ax = plt.subplots(2, 2, figsize=(11.5, 7.2), layout="constrained")
    for panel, title, column, color in (
        (ax[0, 0], "平均轮廓系数", "mean_silhouette", blue),
        (ax[0, 1], "平均簇内平方和", "mean_inertia", green)
    ):
        axis(panel, title)
        values = [float(row[column]) for row in summaries]
        panel.plot(candidates, values, marker="o", lw=2.1, color=color)
        panel.set_xticks(candidates)
        panel.set_xlabel("聚类数 k", color=ink, fontsize=11)
        panel.margins(x=0.08, y=0.22)
        if column == "mean_silhouette":
            panel.annotate(f"k = 2    {values[0]:.4f}", (2, values[0]), (10, -1),
                           textcoords="offset points", color=color, fontsize=11)
    axis(ax[1, 0], "选定两个簇后的收敛过程")
    # 五个种子中的三条轨迹来自配套逐轮记录。种子 43 和 44 的后几轮接近。
    for seed, color, marker in [(42, blue, "o"), (43, green, "s"), (44, "#BA6B2F", "^")]:
        run = [r for r in iters if int(r["seed"]) == seed and int(r["k"]) == 2]
        ax[1, 0].plot([int(r["iter"]) for r in run], [float(r["inertia"]) for r in run],
                      marker=marker, lw=1.8, label=f"种子 {seed}", color=color)
    ax[1, 0].legend(frameon=False, fontsize=10)
    ax[1, 0].set_xlabel("更新轮数", color=ink, fontsize=11)
    ax[1, 0].set_ylabel("簇内平方和", color=ink)
    axis(ax[1, 1], "各偏好组的分群结果（人）")
    below = np.zeros(4)
    for key, color in (("0", blue), ("1", green)):
        values = [groups[str(i)].get(key, 0) for i in range(4)]
        ax[1, 1].bar(range(4), values, bottom=below, width=0.56, color=color, label="簇 " + key)
        below += np.array(values)
    ax[1, 1].set_xticks(range(4), [f"组 {i}" for i in range(4)])
    ax[1, 1].set_ylim(0, 102)
    ax[1, 1].legend(frameon=False, ncols=2, loc="upper center", fontsize=10)
    finish(fig, "clustering.png")

    scores = rows("results/lr_grid.csv")
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.45), layout="constrained")
    for panel, protocol, name, color in (
        (ax[0], "exact_text", "按原文划分", blue),
        (ax[1], "sentence_template", "按句式划分", green)
    ):
        subset = [r for r in scores if r["protocol"] == protocol and
                  float(r["lr"]) == 0.1 and float(r["l2"]) == 0.0001]
        values = [float(r["val_macro_f1"]) for r in subset]
        labels = (["划分 " + str(i + 1) for i in range(len(subset))] if protocol == "exact_text"
                  else [f"第 {int(r['fold']) + 1} 折" for r in subset])
        axis(panel, f"{name}    均值 {np.mean(values):.4f}")
        bar = panel.bar(np.arange(len(values)), values, width=0.58, color=color)
        panel.set_xticks(np.arange(len(values)), labels)
        panel.set_ylim(0, 1.06)
        panel.set_ylabel("验证集 Macro-F1", fontsize=11, color=ink)
        panel.bar_label(bar, fmt="%.3f", color=ink, padding=3, fontsize=10)
    finish(fig, "group_validation.png")

    records = rows("results/rec_runs.csv")
    methods = [("popularity", "热门"), ("itemknn", "ItemKNN"), ("mf", "MF"), ("socialmf_fixed", "SocialMF")]
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.35), layout="constrained")
    for panel, column, heading, color in (
        (ax[0], "p_at_10", "全部 320 人", blue),
        (ax[1], "cold_p_at_10", "冷启动 20 人", green)
    ):
        axis(panel, heading + "    平均 P@10")
        means = []
        for key, _ in methods:
            vals = [float(r[column]) for r in records if r["tie_rule"] == "item_id_asc" and r["model"] == key]
            if len(vals) != 10:
                raise ValueError("留出记录条数有误")
            means.append(np.mean(vals))
        bars = panel.bar(np.arange(4), means, width=0.59, color=color)
        panel.set_xticks(np.arange(4), [name for _, name in methods])
        panel.set_ylim(0, 1.2 * max(means))
        panel.bar_label(bars, fmt="%.4f", padding=3, color=ink, fontsize=11)
    finish(fig, "top10.png")

    slices = rows("results/perf_slices.csv")
    # 每个分位数按相应请求集合单独统计。
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 3.45), layout="constrained")
    for panel, title, key in ((left, "客户端 P95（毫秒）", "client_total_ms_p95"),
                              (right, "服务端 P95（毫秒）", "server_total_ms_p95")):
        axis(panel, title)
        top = 0
        for i, (suffix, name, color) in enumerate((("off", "关闭", "#63819B"), ("on", "开启", green))):
            vals = [float(next(r[key] for r in slices if r["variant"] == "day4-opt-" + suffix
                               and r["concurrency"] == "8" and r["cache_state"] == group))
                    for group in ("cold", "hot", "all")]
            top = max(top, max(vals))
            b = panel.bar(np.arange(3) + (i - .5) * .38, vals, width=.36, label=name, color=color)
            panel.bar_label(b, fmt="%.3f", padding=3, color=ink, fontsize=10)
        panel.set_xticks(np.arange(3), ["首次查询", "重复查询", "全部请求"])
        panel.set_ylim(0, 1.39 * top)
        panel.legend(ncols=2, loc="upper center", frameon=False, fontsize=11)
    finish(fig, "request_p95.png")

    curve = rows("reports/hparam/curves/lr/lr02.csv")
    epochs = [int(x["epoch"]) for x in curve]
    fig, pair = plt.subplots(1, 2, figsize=(11, 3.65), layout="constrained")
    axis(pair[0], "平均交叉熵与 L2 惩罚之和")
    axis(pair[1], "验证集 Macro-F1")
    for key, label, color in [("train_loss", "拟合", blue), ("val_loss", "验证", green)]:
        pair[0].plot(epochs, [float(x[key]) for x in curve], lw=2.2, label=label, color=color)
    pair[0].legend(frameon=False, fontsize=11)
    pair[1].plot(epochs, [float(x["val_macro_f1"]) for x in curve], lw=2.2, color=blue)
    pair[1].set_ylim(0.68, 0.95)
    for ax, key, label in zip(pair, ["val_loss", "val_macro_f1"], ["验证损失", "验证 Macro-F1"]):
        ax.set_xticks([1, 100, 200, 300, 400])
        ax.set_xlabel("训练轮次", color=ink, fontsize=11)
        ax.text(0.46, 0.35, label + " " + curve[-1][key], color=ink, transform=ax.transAxes, fontsize=11)
    finish(fig, "lr02.png")

    def bars(filename, titles, groups, methods, values):
        fig, axes = plt.subplots(1, 2, figsize=(11, 3.65), layout="constrained")
        for ax, title, names, panel in zip(axes, titles, groups, values):
            axis(ax, title)
            x = np.arange(len(names))
            for i, vals in enumerate(panel):
                b = ax.bar(x + (i - 0.5) * 0.35, vals, width=0.34, color=[blue, green][i], label=methods[i])
                ax.bar_label(b, padding=2, fontsize=11, color=ink)
            ax.set_xticks(x, names)
            ax.set_ylim(0, max(map(max, panel)) * 1.36)
            ax.legend(fontsize=11, ncols=2, loc="upper center", frameon=False)
        finish(fig, filename)

    course = read("reports/llm/course_check.json")
    orig = course["scores"]["first_200"]
    tests = [course["perturbations_first_200"][k] for k in ("layout", "separated")]
    bars("formats.png", ["与原标签一致（共 200 条）", "与扰动前判断相同（共 200 条）"],
         [["原句", "全角加空格", "间隔点"], ["全角加空格", "间隔点"]], ["关键词规则", "语境规则"],
         [[[orig[k]["correct"]] + [v[k]["correct"] for v in tests] for k in "AN"],
          [[v[k]["same_label"] for v in tests] for k in "AN"]])
    z = read("reports/llm/audit_generalization.json")["scores"]
    bars("generalization.png", ["100 条新消息中各类判对数", "72 条单句与 36 对语境"],
         [["正常", "广告", "辱骂", "隐私"], ["单句判对", "两句均判对"]], ["语境规则", "扩展分类器"],
         [[np.diag(z["original"][k]["confusion"]) for k in "ND"],
          [[z["contrasts"][k]["correct"], z["contrasts"][k]["pairs_correct"]] for k in "ND"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="复算并核对现有报告附件")
    parser.add_argument("--plots", type=Path, help="另存三张实验图的目录")
    args = parser.parse_args()
    dataset = data.load_all(str(ROOT / "data"))
    results = {"classification": classification(dataset["texts"]),
               "recommendation": recommendation(dataset), "audit": audit(dataset["texts"])}
    if args.check:
        saved = read("reports/report_checks/evidence.json")
        if results != saved:
            raise SystemExit("复算结果与归档不一致，请核对源码、数据和 NumPy 同分排序。")
        print("OK reports/report_checks/evidence.json")
    else:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    if args.plots:
        plot(args.plots)
