"""在相同的原文和句式划分上比较四种分类器。运行时不改写任何训练输入。"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "scripts")]
import data
import supervised
from experiment_classification import LABEL_TEMPLATES, _metrics, build_protocol_splits, normalize_template

INTENT = {t: name for name, templates in LABEL_TEMPLATES.items() for t in templates}
PARAMS = {
    "logreg": {"lr": 0.1, "l2": 0.0001, "epochs": 400},
    "knn": {"k": 3},
    "nb": {},
    "tree": {"max_depth": 6},
}
MODES = ("count", "binary", "bigram", "template_targets")


def require(valid, message):
    if not valid:
        raise ValueError(message)


def compare(rows, split, mode):
    fit, val = split["fit"], split["val"]
    part = [rows[i] for i in fit + val]
    n = len(fit)
    feature = mode
    if mode == "template_targets":
        # 这一项只改拟合行的目标，单字计数和验证集原标签保持不变。
        feature = "count"
        part[:n] = [dict(row, label=INTENT[normalize_template(row["text"])]) for row in part[:n]]
    x, y, vocab, names = data.build_text_matrix(part, fit_indices=range(n), features=feature)
    require([names[j] for j in y[n:]] == [rows[i]["label"] for i in val], "验证标签有变化")
    for model, params in PARAMS.items():
        features = x.astype(np.float64) if model == "logreg" else x
        clf = supervised.MODELS[model](**params).fit(features[:n], y[:n])
        metrics = _metrics(y[n:], clf.predict(features[n:]))
        yield dict(split=split["split_id"], scope=split["protocol"], model=model, mode=mode,
                   dimension=len(vocab), fit=n, val=len(val), **metrics)


def run():
    with (ROOT / "data/texts.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    pool, test = data.train_test_split(list(range(len(rows))), .25, seed=7)
    require((len(pool), len(test)) == (675, 225), "课程划分已变化")
    with (ROOT / "results/lr_splits.csv").open(encoding="utf8", newline="") as f:
        archived = {r["split_id"]: r for r in csv.DictReader(f)}
    results = []
    for s in build_protocol_splits(rows, pool):
        fit, val = s["fit"], s["val"]
        require(set(fit + val) == set(pool) and set(fit).isdisjoint(val)
                and set(test).isdisjoint(fit + val), "训练池与留出集有交集")
        for key in ("fit", "val"):
            ids = [rows[i]["text_id"] for i in s[key]]
            require(ids == archived[s["split_id"]][key + "_text_ids"].split(";"), "分组编号变化")
        require(not s["exact_group_overlap"], "同文跨组")
        if s["protocol"] == "sentence_template":
            require(not s["template_group_overlap"], "同句式跨组")
        for mode in MODES:
            results.extend(compare(rows, s, mode))

    def mean_f1(scope, model, mode):
        vals = [r["macro_f1"] for r in results if (r["scope"], r["model"], r["mode"]) == (scope, model, mode)]
        require(len(vals) == (5 if scope == "exact_text" else 4), "划分次数不符")
        return round(float(np.mean(vals)), 6)

    summary = {scope: {model: {mode: mean_f1(scope, model, mode) for mode in MODES}
                       for model in PARAMS} for scope in ("exact_text", "sentence_template")}
    controls = json.loads((HERE / "corrections.json").read_text(encoding="utf8"))
    require(summary["sentence_template"]["logreg"] == controls["classification"]["template_macro_f1"],
            "逻辑回归的四折均值与前次对照不一致")
    return {"split_seed": 7, "n": len(results), "settings": PARAMS,
            "splits": "results/lr_splits.csv", "summary": summary, "runs": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    record = run()
    if args.check:
        require(record == json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf8")),
                "分组验证与存档不一致")
        print("OK", record["n"], "runs", record["summary"]["sentence_template"])
    else:
        print(json.dumps(record, ensure_ascii=False, indent=2))
