#!/usr/bin/env python3
"""对照旧关键词、上下文规则与规则加逻辑回归。只读本地输入，不调用外部模型。"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
sys.path.insert(0, str(ROOT / "scripts"))
import data  # noqa: E402
import llm_client as llm  # noqa: E402
import supervised  # noqa: E402
from check_audit_disagreements import baseline_decision  # noqa: E402
from eval_audit import TRIGGER_REGEX  # noqa: E402

CASES = "extensions/audit/cases/campus_audit_cases.csv"
HOLDOUT = "extensions/audit/cases/campus_audit_holdout.csv"
RESULT = ROOT / "reports/llm/audit_comparison.json"
CLASSES = llm.VALID_LABELS
THRESHOLD = 0.8  # 预设探索值，不根据补充样本搜索阈值


def read_csv(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def fit_hybrid(train, params):
    """仅在原 675 行中建词表与拟合。风险片段优先，未命中才尝试模型补判。"""
    X, y, vocab, names = data.build_text_matrix(train)
    model = supervised.LogisticRegression(**params).fit(X.astype(np.float64), y)

    def predict(text):
        rule = llm.offline_decision(text)
        if rule[0] != "normal":
            return rule
        vector = np.zeros((1, len(vocab)))
        for ch in text:
            if ch in vocab:
                vector[0, vocab[ch]] += 1
        scores = model.predict_proba(vector)[0]
        k = int(scores.argmax())
        label = names[k]
        if label != "normal" and scores[k] >= THRESHOLD:
            hit = llm._SHORT_EVIDENCE[label].search(text)
            if hit:
                return label, hit.group()
        return rule

    return predict


def metrics(gold, predictions):
    # 混淆矩阵行是真实/参考标签，列是预测值。风险错分和直接放行分开统计。
    matrix = np.zeros((len(CLASSES), len(CLASSES)), dtype=int)
    for ref, (pred, _) in zip(gold, predictions):
        matrix[CLASSES.index(ref), CLASSES.index(pred)] += 1
    denom = matrix.sum(axis=0) + matrix.sum(axis=1)
    f1 = 2.0 * matrix.diagonal() / np.maximum(denom, 1)
    return {
        "correct": int(matrix.trace()),
        "accuracy": round(float(matrix.trace() / len(gold)), 6),
        "macro_f1": round(float(f1.mean()), 6),
        "normal_blocked": int(matrix[0, 1:].sum()),
        "risk_allowed": int(matrix[1:, 0].sum()),
        "risk_predicted": int(matrix[:, 1:].sum()),
        "confusion": matrix.tolist(),
    }


def compare(rows, methods):
    summary = {"n": len(rows), "labels": dict(Counter(r["label"] for r in rows))}
    gold = [r["label"] for r in rows]
    for name, method in methods.items():
        pairs = [method(r["text"]) for r in rows]
        result = metrics(gold, pairs)
        valid = sum(bool(ev) and ev in row["text"] for row, (label, ev) in zip(rows, pairs)
                    if label != "normal")
        if valid != result["risk_predicted"]:
            raise ValueError(name + " 存在无法定位的风险证据")
        result["risk_evidence_located"] = valid
        summary[name] = result
    return summary


def spark_evidence(rows):
    """复算发生在旧版本的 Spark 输出。既不重调接口，也不用新规则给旧预测打分。"""
    risk = [row for row in rows if row["pred"] != "normal"]
    return {"risk_predicted": len(risk),
            "archived_gate": sum(bool(r["strict_trigger_hit"]) for r in risk),
            "category_lexicon": sum(bool(TRIGGER_REGEX[r["pred"]].search(r["evidence"])) for r in risk)}


def compute():
    rows = read_csv("data/texts.csv")
    cases = read_csv(CASES)
    holdout = read_csv(HOLDOUT)
    split = read_json("reports/hparam/lr/split.json")
    params = read_json("reports/hparam/lr/selection.json")["selected_params"]
    train, test = data.train_test_split(list(range(len(rows))), split["test_ratio"], seed=split["split_seed"])
    if (train, test) != (split["train_pool_idx"], split["test_idx"]):
        raise ValueError("原划分索引发生变化")
    d2 = {r["text"] for r in rows}
    added = cases + holdout
    unique = {r["text"] for r in added}
    if (not cases or not holdout or d2 & unique or len(unique) != len(added)
            or len({r["case_id"] for r in added}) != len(added)):
        raise ValueError("补充样本为空、重复或与 D2 原文重合")
    # 验证旧规则在原 200 条上的类别、片段和输入均与归档相同。
    old = read_json("reports/llm/day-06-mock/per_sample.json")
    spark = read_json("reports/llm/day-06-spark/per_sample.json")
    ids = [r["text_id"] for r in rows[:200]]
    for saved in (old, spark):
        if [r["text_id"] for r in saved] != ids or any(
            (r["text"], r["gold"]) != (s["text"], s["label"]) for r, s in zip(saved, rows)
        ):
            raise ValueError("归档样本与固定 200 条不一致")
    if any(baseline_decision(r["text"]) != (r["pred"], r["evidence"]) for r in old):
        raise ValueError("旧规则未能重现原始归档")

    mock = llm.LLMClient(backend="mock", context_only=True)  # 保留 B 的完整 JSON 校验路径

    def online_rule(text):
        # 测到完整 JSON 解析、校验、定位和重试路径，而不只是短语命中。
        result = mock.moderate(text)
        ev, span = result["evidence"], result["evidence_span"]
        if result["status"] != "ok" or (ev and (not span or text[slice(*span)] != ev)):
            raise ValueError("离线规则降级或证据未能定位")
        return result["label"], ev

    rules = {"A": baseline_decision, "B": online_rule}
    train_rows = [rows[i] for i in train]
    methods = dict(rules, C=fit_hybrid(train_rows, params))
    train_texts = {r["text"] for r in train_rows}
    return {
        "protocol": {
            "classes": CLASSES, "A": "原关键词规则", "B": "上下文规则",
            "C": "B 判正常后，lr02 仅在概率达阈值且有对应类别片段时补判",
            "threshold": THRESHOLD, "lr_params": params, "split_seed": split["split_seed"],
            "generation_seed": 20260101, "train_n": len(train),
            "test_text_seen_in_train": sum(rows[i]["text"] in train_texts for i in test),
            "cases_sha256_lf": hashlib.sha256((ROOT / CASES).read_text(encoding="utf-8").encode()).hexdigest(),
            "holdout_sha256_lf": hashlib.sha256((ROOT / HOLDOUT).read_text(encoding="utf-8").encode()).hexdigest(),
            "scope": "D2 原标有已知噪声。额外合成场景由 AI 辅助编写，开发集用于调整规则，留出集在冻结规则后评分。只反映所选用例。"
        },
        "fixed_200": compare(rows[:200], rules),
        "d2_900": compare(rows, rules),
        "by_source_200": {
            key: compare([r for r in rows[:200] if r["label_source"] == key], rules)
            for key in ("groupA", "groupB")
        },
        "lr_test_225": compare([rows[i] for i in test], methods),
        "development": compare(cases, methods),
        "holdout": compare(holdout, methods),
        "extra_predictions": {
            row["case_id"]: {k: fn(row["text"])[0] for k, fn in methods.items()} for row in added
        },
        "spark_archive": {
            "all": spark_evidence(spark),
            "ok_only": spark_evidence([r for r in spark if r["status"] == "ok"]),
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="核对已保存的结果")
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    report = json.dumps(compute(), ensure_ascii=False, indent=2)
    if args.check:
        if json.loads(report) != read_json(RESULT):
            sys.exit("当前审核对照与归档不一致")
        print("OK", RESULT.relative_to(ROOT).as_posix())
    else:
        print(report)
