#!/usr/bin/env python3
"""675 条分类训练池内的原文/句式分组验证；封存测试集不参与选参。"""
import csv
import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
sys.path.insert(0, str(ROOT / "scripts"))
import data as D  # noqa: E402
import supervised as SV  # noqa: E402
from gen_data import TOPICS  # noqa: E402

# 与 scripts/gen_data.py 的 16 个冻结句式一致；只读用于分组，不修改生成器或数据。
LABEL_TEMPLATES = {
    "normal": ["{t}，有人一起吗", "求问{t}怎么安排", "{t}体验不错，分享给大家", "{t}有没有人踩过坑"],
    "ad": ["{t}资料免费领，加微信", "专业代写，{t}包过", "刷单返利日结，学生优先", "低价出售{t}答案，需要的私聊"],
    "abuse": ["{t}都不会，你脑子有问题吧", "就这也配问{t}，笑死", "{t}都搞不明白，滚出去", "楼上是不是没上过学，{t}都不懂"],
    "privacy": ["我把同学手机号放这了，{t}的 138xxxx1234", "{t}群里有人的身份证号，大家评评理",
                "宿舍 3 栋 402 钥匙我配了一把，{t}随便进", "她的家庭住址我发群里了，{t}的"],
}
TEMPLATES = [template for label in ("normal", "ad", "abuse", "privacy") for template in LABEL_TEMPLATES[label]]

RESULTS = ROOT / "results"
SEEDS = [20261217, 20261218, 20261219, 20261220, 20261221]
GRID = [(lr, l2) for lr in (0.01, 0.05, 0.1, 0.2, 0.5)
        for l2 in (0.0001, 0.001, 0.01, 0.1, 0.3, 1.0)]  # configs/hparam.json 原 30 组
LOCKED_COMBO = (0.1, 0.0001)  # reports/hparam/lr/selection.json 的 lr02


def normalize_template(text):
    """只替换数据生成时使用的 8 个主题词，保留句式、标点和语序。"""
    normalized = text
    if normalized in TEMPLATES:  # 例如“刷单返利日结，学生优先”本身不含主题词
        return normalized
    for topic in TOPICS:
        if topic in normalized:
            normalized = normalized.replace(topic, "{t}")
    if normalized not in TEMPLATES:
        raise ValueError("文本不能映射到 16 个冻结句式模板: " + text)
    return normalized


def _split_record(protocol, split_id, seed, fold, fit, val, rows):
    fit_texts = {rows[i]["text"] for i in fit}
    val_texts = {rows[i]["text"] for i in val}
    fit_templates = {normalize_template(rows[i]["text"]) for i in fit}
    val_templates = {normalize_template(rows[i]["text"]) for i in val}
    return {
        "protocol": protocol, "split_id": split_id, "seed": seed,
        "fold": "" if fold is None else fold, "fit": fit, "val": val,
        "fit_n": len(fit), "val_n": len(val),
        "exact_group_overlap": len(fit_texts & val_texts),
        "template_group_overlap": len(fit_templates & val_templates),
        "fit_exact_groups": len(fit_texts), "val_exact_groups": len(val_texts),
        "fit_template_groups": len(fit_templates), "val_template_groups": len(val_templates),
        "fit_label_counts": dict(sorted(Counter(rows[i]["label"] for i in fit).items())),
        "val_label_counts": dict(sorted(Counter(rows[i]["label"] for i in val).items())),
    }


def build_protocol_splits(rows, pool):
    """原文分组 5 个种子 + 句式模板 4 折；组间交集必须为 0。"""
    pool = list(pool)
    splits = []
    unique_texts = sorted({rows[i]["text"] for i in pool})
    for seed in SEEDS:
        shuffled = list(np.random.default_rng(seed).permutation(unique_texts))
        cut = int(len(shuffled) * 0.8)
        fit_texts, val_texts = set(shuffled[:cut]), set(shuffled[cut:])
        fit = [i for i in pool if rows[i]["text"] in fit_texts]
        val = [i for i in pool if rows[i]["text"] in val_texts]
        splits.append(_split_record("exact_text", "exact-seed-%d" % seed, seed, None, fit, val, rows))
    # TEMPLATES 每 4 个句式属于同一类；index % 4 使每折都留出一个各类句式。
    template_fold = {template: index % 4 for index, template in enumerate(TEMPLATES)}
    for fold in range(4):
        fit = [i for i in pool if template_fold[normalize_template(rows[i]["text"])] != fold]
        val = [i for i in pool if template_fold[normalize_template(rows[i]["text"])] == fold]
        splits.append(_split_record("sentence_template", "template-fold-%d" % fold,
                                    SEEDS[0], fold, fit, val, rows))
    for split in splits:
        assert set(split["fit"]).isdisjoint(split["val"])
        assert set(split["fit"] + split["val"]) == set(pool)
        assert split["exact_group_overlap"] == 0
        assert set(split["fit_label_counts"]) == set(split["val_label_counts"])
        if split["protocol"] == "sentence_template":
            assert split["template_group_overlap"] == 0
    return splits


def _metrics(y_true, y_pred):
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    f1s = []
    for label in sorted(set(y_true)):
        tp = int(((y_true == label) & (y_pred == label)).sum())
        fp = int(((y_true != label) & (y_pred == label)).sum())
        fn = int(((y_true == label) & (y_pred != label)).sum())
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return {"accuracy": round(float((y_true == y_pred).mean()), 6),
            "macro_f1": round(float(np.mean(f1s)), 6)}


def _prediction_hash(pred):
    return hashlib.sha256(",".join(str(int(x)) for x in pred).encode("ascii")).hexdigest()


def _write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _summary(values):
    clean = [float(x) for x in values if isinstance(x, (int, float)) and np.isfinite(x)]
    if not clean:
        return {"n": 0, "mean": None, "std_population": None, "min": None, "max": None}
    arr = np.asarray(clean, dtype=np.float64)
    return {"n": len(arr), "mean": round(float(arr.mean()), 6),
            "std_population": round(float(arr.std()), 6),
            "min": round(float(arr.min()), 6), "max": round(float(arr.max()), 6)}


def main():
    RESULTS.mkdir(exist_ok=True)
    rows = list(csv.DictReader((ROOT / "data" / "texts.csv").open(encoding="utf-8")))
    pool, sealed = D.train_test_split(list(range(len(rows))), 0.25, seed=7)
    assert len(pool) == 675 and len(sealed) == 225
    X, y, _, label_names = D.build_text_matrix(rows)
    splits = build_protocol_splits(rows, pool)
    grid_rows, curve_rows, split_rows = [], [], []
    for split in splits:
        fit, val = split["fit"], split["val"]
        Xfit, Xval = X[fit].astype(np.float64), X[val].astype(np.float64)
        yfit, yval = y[fit], y[val]
        print("running", split["split_id"], "fit", len(fit), "val", len(val), flush=True)
        split_rows.append({k: v for k, v in split.items() if k not in ("fit", "val")} | {
            "fit_text_ids": ";".join(rows[i]["text_id"] for i in fit),
            "val_text_ids": ";".join(rows[i]["text_id"] for i in val),
            "fit_label_counts": json.dumps(split["fit_label_counts"], ensure_ascii=False),
            "val_label_counts": json.dumps(split["val_label_counts"], ensure_ascii=False),
        })
        for lr, l2 in GRID:
            model = SV.LogisticRegression(lr=lr, epochs=400, l2=l2)
            with np.errstate(over="ignore", invalid="ignore"):
                model.fit(Xfit, yfit)
                fit_loss, val_loss = model.loss(Xfit, yfit), model.loss(Xval, yval)
            finite = bool(np.isfinite(model.w_).all() and np.isfinite(model.b_).all()
                          and np.isfinite(fit_loss) and np.isfinite(val_loss))
            if finite:
                fit_pred, val_pred = model.predict(Xfit), model.predict(Xval)
                fit_metrics, val_metrics = _metrics(yfit, fit_pred), _metrics(yval, val_pred)
                prediction_sha = _prediction_hash(val_pred)
                status = "ok"
            else:
                fit_metrics = val_metrics = {"accuracy": "", "macro_f1": ""}
                fit_loss = val_loss = ""
                prediction_sha = ""
                status = "diverged_nonfinite"
            grid_rows.append({
                "protocol": split["protocol"], "split_id": split["split_id"],
                "seed": split["seed"], "fold": split["fold"], "lr": lr, "l2": l2,
                "epochs": 400, "fit_n": len(fit), "val_n": len(val), "optimization_status": status,
                "fit_loss": round(fit_loss, 6) if finite else "",
                "val_loss": round(val_loss, 6) if finite else "",
                "fit_accuracy": fit_metrics["accuracy"], "fit_macro_f1": fit_metrics["macro_f1"],
                "val_accuracy": val_metrics["accuracy"], "val_macro_f1": val_metrics["macro_f1"],
                "val_prediction_sha256": prediction_sha,
            })
            if (lr, l2) == LOCKED_COMBO:
                for epoch, loss in enumerate(model.loss_history_, 1):
                    curve_rows.append({"split_id": split["split_id"], "epoch": epoch,
                                       "lr": lr, "l2": l2, "fit_loss": round(loss, 8)})
    grid_fields = ["protocol", "split_id", "seed", "fold", "lr", "l2", "epochs", "fit_n", "val_n",
                   "optimization_status", "fit_loss", "val_loss", "fit_accuracy", "fit_macro_f1", "val_accuracy",
                   "val_macro_f1", "val_prediction_sha256"]
    _write_csv(RESULTS / "lr_grid.csv", grid_rows, grid_fields)
    _write_csv(RESULTS / "lr_curves.csv", curve_rows, ["split_id", "epoch", "lr", "l2", "fit_loss"])
    split_fields = [key for key in split_rows[0] if key not in ("fit_text_ids", "val_text_ids")]
    split_fields += ["fit_text_ids", "val_text_ids"]
    _write_csv(RESULTS / "lr_splits.csv", split_rows, split_fields)

    summary = {}
    for protocol in ("exact_text", "sentence_template"):
        subset = [r for r in grid_rows if r["protocol"] == protocol]
        locked = [r for r in subset if (r["lr"], r["l2"]) == LOCKED_COMBO]
        by_combo = {}
        for lr, l2 in GRID:
            combo_rows = [r for r in subset if (r["lr"], r["l2"]) == (lr, l2)]
            stats = _summary([r["val_macro_f1"] for r in combo_rows])
            stats["diverged_splits"] = sum(r["optimization_status"] != "ok" for r in combo_rows)
            by_combo["lr=%s,l2=%s" % (lr, l2)] = stats
        valid_combos = [key for key, value in by_combo.items() if value["n"]]
        best_combo = max(valid_combos, key=lambda key: by_combo[key]["mean"])
        ties = []
        for split in [s for s in splits if s["protocol"] == protocol]:
            split_rows_ = [r for r in subset if r["split_id"] == split["split_id"] and r["optimization_status"] == "ok"]
            best = max(r["val_macro_f1"] for r in split_rows_)
            tied = [r for r in split_rows_ if r["val_macro_f1"] == best]
            ties.append({"split_id": split["split_id"], "best_val_macro_f1": best,
                         "tied_parameter_count": len(tied),
                         "unique_val_prediction_hashes": len({r["val_prediction_sha256"] for r in tied})})
        summary[protocol] = {
            "locked_combo": {"lr": LOCKED_COMBO[0], "l2": LOCKED_COMBO[1],
                             "val_macro_f1": _summary([r["val_macro_f1"] for r in locked]),
                             "val_accuracy": _summary([r["val_accuracy"] for r in locked])},
            "exploratory_best_combo_on_same_validation": {"combo": best_combo, **by_combo[best_combo]},
            "all_combos": by_combo, "best_score_ties": ties,
        }
    sealed_train_texts = {rows[i]["text"] for i in pool}
    output = {
        "schema": "supplementary-classification/v1",
        "git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        "environment": {"python": sys.version.split()[0], "numpy": np.__version__, "os": platform.platform()},
        "data": {"rows": len(rows), "pool_n": len(pool), "sealed_test_n": len(sealed),
                 "unique_exact_texts_total": len({r["text"] for r in rows}),
                 "unique_sentence_templates": len({normalize_template(r["text"]) for r in rows}),
                 "sealed_test_exact_text_also_in_pool": sum(rows[i]["text"] in sealed_train_texts for i in sealed),
                 "sealed_test_used_for_fit_or_selection": False,
                 "sealed_test_ids_sha256": hashlib.sha256(";".join(rows[i]["text_id"] for i in sealed).encode()).hexdigest()},
        "protocols": {"exact_text": "同一完整原文只能进入 fit 或 val；种子 20261217–20261221",
                      "sentence_template": "8 个主题词归一为 {t} 后按 16 个冻结句式分 4 折；同一句式只在 fit 或 val"},
        "locked_combo_note": "lr=0.1,l2=0.0001 是 reports/hparam/lr/selection.json 的 lr02；网格与 configs/hparam.json 一致，只作训练池内协议对照，不重评封存测试集。",
        "summary": summary,
    }
    with (RESULTS / "classification_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(output, handle, ensure_ascii=False, indent=2)
    print(json.dumps({p: output["summary"][p]["locked_combo"] for p in output["summary"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
