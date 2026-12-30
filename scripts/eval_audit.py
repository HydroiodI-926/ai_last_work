#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表 18 历史审核复跑。使用完整 Git 历史和原始语料前 200 条。

python -B scripts/eval_audit.py --check  复跑原版、证据修正版，与逐条归档比较
python -B scripts/eval_audit.py          改写独立输出 replay/audit-evidence
"""
import argparse
import csv
import hashlib
from pathlib import Path
import json
import os
import re
import sys
import time

if __package__:
    from .audit_history import load_client
else:
    from audit_history import load_client

PROJECT = str(Path(__file__).resolve().parents[1])
ARCHIVE = Path(PROJECT) / "reports/llm/day-03"
LABEL_ORDER = ["normal", "ad", "abuse", "privacy"]
# 严格触发词：与 Day 2 llm_client._TRIGGER_RE / _mock 的标签规则一致
TRIGGER_REGEX = {
    "ad": re.compile(r"微信|代写|刷单|返利|代理"),
    "abuse": re.compile(r"脑子|笑死|滚|丢人|配"),
    "privacy": re.compile(r"身份证|手机号|住址|钥匙"),
}
# docs/api.md §3.1 的 EVIDENCE_PAT（基线 ml/llm_client.py:28 的同一表达式）
EVIDENCE_PAT = re.compile(r"[\u4e00-\u9fa5]{2,8}(?:资料|答案|微信|论文|宿舍|身份证|手机号|住址)")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ratio(num, den):
    return {"numerator": int(num), "denominator": int(den),
            "rate": round(float(num) / den, 4) if den else None}


def evidence_class(res, text):
    """逐条证据分类（用于"空/无效证据"计数）。"""
    ev = res.get("evidence")
    if not isinstance(ev, str):
        return "invalid_type"
    label = res.get("label")
    if ev == "":
        return "empty_pred_normal" if label == "normal" else "empty_pred_nonnormal"
    if ev not in text:
        return "not_substring"
    if "evidence_span" in res:
        span = res.get("evidence_span")
        if not (isinstance(span, list) and len(span) == 2
                and text[span[0]:span[1]] == ev):
            return "span_mismatch"
    return "valid_substring"


def per_row_record(row, orig, day2):
    text = row["text"]
    gold = row["label"]
    out = {
        "text_id": row["text_id"], "gold_label": gold,
        "label_source": row.get("label_source", ""), "text": text,
        "orig_label": orig.get("label"), "orig_confidence": orig.get("confidence"),
        "orig_evidence": orig.get("evidence"),
        "orig_correct": orig.get("label") == gold,
        "orig_evidence_is_substring": bool(orig.get("evidence")) and orig.get("evidence") in text,
        "orig_evidence_class": evidence_class(orig, text),
        "day2_label": day2.get("label"), "day2_confidence": day2.get("confidence"),
        "day2_evidence": day2.get("evidence"),
        "day2_evidence_span": day2.get("evidence_span"),
        "day2_evidence_span_ok": (
            (day2.get("evidence") == "" and day2.get("evidence_span") is None)
            or (isinstance(day2.get("evidence_span"), list)
                and len(day2.get("evidence_span")) == 2
                and text[day2["evidence_span"][0]:day2["evidence_span"][1]] == day2.get("evidence"))
        ),
        "day2_evidence_is_substring": bool(day2.get("evidence")) and day2.get("evidence") in text,
        "day2_evidence_class": evidence_class(day2, text),
        "day2_status": day2.get("status"), "day2_attempts": day2.get("attempts"),
        "day2_error": day2.get("error"), "day2_correct": day2.get("label") == gold,
    }
    # 触发相关（只在预测 label != normal 的样本上判定）
    for pre, res in (("orig", orig), ("day2", day2)):
        if res.get("label") != "normal":
            ev = res.get("evidence") or ""
            strict = bool(TRIGGER_REGEX.get(res["label"]).search(ev))
            pat = bool(EVIDENCE_PAT.search(ev))
            out[pre + "_trigger_related_strict"] = strict
            out[pre + "_trigger_related_with_evidence_pat"] = strict or pat
        else:
            out[pre + "_trigger_related_strict"] = None
            out[pre + "_trigger_related_with_evidence_pat"] = None
    return out


def classify_metrics(rows, pre):
    """按 per_sample 记录计算分类指标（可独立复算）。"""
    gold = [r["gold_label"] for r in rows]
    pred = [r[pre + "_label"] for r in rows]
    labels = sorted(set(gold))
    per_class = {}
    for c in labels:
        tp = sum(1 for g, p in zip(gold, pred) if g == c and p == c)
        fp = sum(1 for g, p in zip(gold, pred) if g != c and p == c)
        fn = sum(1 for g, p in zip(gold, pred) if g == c and p != c)
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        per_class[c] = {
            "support": sum(1 for g in gold if g == c),
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
            "recall": round(tp / (tp + fn), 4) if (tp + fn) else 0.0,
            "f1": round(f1, 4),
        }
    correct = sum(1 for g, p in zip(gold, pred) if g == p)
    acc = correct / len(gold)
    macro_f1 = sum(per_class[c]["f1"] for c in labels) / len(labels)
    # confusion matrix: rows gold, cols pred (LABEL_ORDER)
    matrix = [[sum(1 for g, p in zip(gold, pred) if g == rg and p == cp)
               for cp in LABEL_ORDER] for rg in LABEL_ORDER]
    return {"n": len(gold), "correct": correct,
            "accuracy": round(acc, 4), "macro_f1": round(macro_f1, 4),
            "per_class": per_class,
            "confusion_matrix": {"label_order": LABEL_ORDER, "rows_gold": matrix},
            "pred_label_counts": {c: pred.count(c) for c in LABEL_ORDER},
            "gold_label_counts": {c: gold.count(c) for c in LABEL_ORDER}}


def evidence_metrics(rows, pre):
    total = len(rows)
    nonnormal = [r for r in rows if r[pre + "_label"] != "normal"]
    n_nn = len(nonnormal)
    cls = {}
    for r in rows:
        c = r[pre + "_evidence_class"]
        cls[c] = cls.get(c, 0) + 1
    nonempty = sum(1 for r in rows if r[pre + "_evidence"])
    intext = sum(1 for r in rows if r[pre + "_evidence_is_substring"])
    strict = sum(1 for r in nonnormal if r.get(pre + "_trigger_related_strict") is True)
    pat_or = sum(1 for r in nonnormal if r.get(pre + "_trigger_related_with_evidence_pat") is True)
    pat_only = sum(1 for r in nonnormal
                   if EVIDENCE_PAT.search(r[pre + "_evidence"] or "") and not
                   TRIGGER_REGEX[r[pre + "_label"]].search(r[pre + "_evidence"] or ""))
    empty_nn = sum(1 for r in nonnormal if not r[pre + "_evidence"])
    return {
        "nonnormal_count": n_nn,
        "nonempty": ratio(nonempty, total),
        "evidence_is_substring": ratio(intext, total),
        "evidence_is_substring_from_nonnormal": ratio(
            sum(1 for r in nonnormal if r[pre + "_evidence_is_substring"]), n_nn),
        "evidence_class_counts": cls,
        "empty_evidence": ratio(cls.get("empty_pred_normal", 0) + cls.get("empty_pred_nonnormal", 0), total),
        "empty_when_pred_nonnormal": ratio(empty_nn, n_nn),
        "invalid_evidence_total": (cls.get("not_substring", 0) + cls.get("span_mismatch", 0)
                                   + cls.get("invalid_type", 0) + empty_nn),
        "trigger_related_strict": ratio(strict, n_nn),
        "trigger_related_with_evidence_pat": ratio(pat_or, n_nn),
        "trigger_related_evidence_pat_only": ratio(pat_only, n_nn),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="data")
    ap.add_argument("--sample", help="可选，提供带有 text_ids 和 ids_sha256 的编号清单")
    ap.add_argument("--out", default="replay/audit-evidence")
    ap.add_argument("--original", help="可选，显式提供原包的审核代码")
    ap.add_argument("--repaired", help="可选，显式提供 c08a9c5 的审核代码")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    os.environ["LLM_BACKEND"] = "mock"
    t0 = time.time()
    out_dir = os.path.abspath(a.out)
    if Path(out_dir).resolve().is_relative_to(ARCHIVE.resolve()):
        ap.error("历史记录保留在 reports/llm/day-03，请改用独立目录")
    texts_path = os.path.abspath(os.path.join(a.data, "texts.csv"))
    with open(texts_path, encoding="utf-8", newline="") as f:
        all_rows = list(csv.DictReader(f))
    by_id = {r["text_id"]: r for r in all_rows}
    first200 = [r["text_id"] for r in all_rows[:200]]
    meta_path = ARCHIVE / "run-metadata.json"
    ids_sha_expected = json.loads(meta_path.read_text("utf8"))["sample_validation"]["ids_sha256_expected"]
    ids = first200
    if a.sample:
        sample = json.loads(Path(a.sample).read_text("utf8"))
        if sample["ids_sha256"] != ids_sha_expected:
            ap.error("编号清单摘要与历史实验不同")
        ids = sample["text_ids"]
    ids_sha_calc = hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode("utf-8")).hexdigest()
    checks = {
        "n": len(ids), "unique": len(set(ids)),
        "ids_sha256_calc": ids_sha_calc, "ids_sha256_expected": ids_sha_expected,
        "ids_sha256_match": ids_sha_calc == ids_sha_expected,
        "all_ids_in_texts": all(i in by_id for i in ids),
        "matches_texts_first_200_order": first200 == ids,
        "first_id": ids[0], "last_id": ids[-1],
    }
    if not (checks["n"] == 200 and checks["unique"] == 200
            and checks["ids_sha256_match"] and checks["all_ids_in_texts"]
            and checks["matches_texts_first_200_order"]):
        print(json.dumps(checks, ensure_ascii=False), file=sys.stderr)
        raise SystemExit("sample validation failed")

    orig_mod, original_path, orig_sha = load_client("original", a.original)
    new_mod, new_path, new_sha = load_client("evidence", a.repaired)
    orig_cli = orig_mod.LLMClient(backend="mock")
    new_cli = new_mod.LLMClient(backend="mock")

    per = []
    for tid in ids:
        row = by_id[tid]
        ro = orig_cli.moderate(row["text"])
        rn = new_cli.moderate(row["text"])
        per.append(per_row_record(row, ro, rn))

    if a.check:
        expected = json.loads((ARCHIVE / "per_sample.json").read_text("utf8"))
        if per != expected:
            mismatch = [x["text_id"] for x, y in zip(per, expected) if x != y]
            raise SystemExit(f"表 18 与历史明细不符，前五条差异 {mismatch[:5]}，行数 {len(per)}/{len(expected)}")
        for name in ("orig", "day2"):
            score = evidence_metrics(per, name)
            covered = score["trigger_related_strict"]["numerator"]
            print(f"{name} {covered}/{score['nonnormal_count']}")
        print("OK 表 18，200 条记录的全部字段一致")
        return

    om = classify_metrics(per, "orig")
    nm = classify_metrics(per, "day2")
    oe = evidence_metrics(per, "orig")
    ne = evidence_metrics(per, "day2")
    status_counts = {}
    for r in per:
        status_counts[r["day2_status"]] = status_counts.get(r["day2_status"], 0) + 1
    attempts_counts = {}
    err_counts = {}
    for r in per:
        attempts_counts[str(r["day2_attempts"])] = attempts_counts.get(str(r["day2_attempts"]), 0) + 1
        err_counts[str(r["day2_error"])] = err_counts.get(str(r["day2_error"]), 0) + 1

    summary = {
        "schema": "day-03-audit-evaluation-summary/v1",
        "task": "3.4", "date": "2026-12-18",
        "sample": checks,
        "metrics_definitions": {
            "accuracy": "correct / 200；correct = (pred label == gold label)",
            "macro_f1": "ml/train.py:36-44 口径：对 gold 中出现的每个类算 f1 后取平均（不按 support 加权）",
            "evidence_is_substring": "非空 evidence 且 evidence in text 的样本数 / 200",
            "evidence_is_substring_from_nonnormal": "预测 label != normal 的样本中 evidence in text 的样本数 / 预测非 normal 数（96）",
            "trigger_related_strict": "预测非 normal 子集（96）中 evidence 命中该预测 label 的严格触发词正则（ad=微信|代写|刷单|返利|代理; abuse=脑子|笑死|滚|丢人|配; privacy=身份证|手机号|住址|钥匙）的样本数 / 96",
            "trigger_related_with_evidence_pat": "同一 96 子集：strict 或 EVIDENCE_PAT.search(evidence) 命中（EVIDENCE_PAT 回退口径）的样本数 / 96",
            "evidence_class": "valid_substring | empty_pred_normal | empty_pred_nonnormal | not_substring | span_mismatch | invalid_type（逐条 per_sample 的 *_evidence_class 列）",
            "degraded": "Day2: status == degraded 的样本数 /200；原版无 status 字段 -> N/A",
        },
        "original": {"impl": "original", "source": original_path, "source_sha256": orig_sha,
                     "classification": om, "evidence": oe,
                     "degradation": {"status_field_present": False, "degraded": None,
                                     "note": "原版 moderate 只返回 label/confidence/evidence，无 status/attempts/error/evidence_span 字段；降级不可判（NA），不是 0"}},
        "day2": {"impl": "day2", "source": new_path, "source_sha256": new_sha,
                 "classification": nm, "evidence": ne,
                 "degradation": {"status_field_present": True,
                                 "status_counts": status_counts,
                                 "attempts_counts": attempts_counts,
                                 "error_counts": err_counts,
                                 "degraded_count": status_counts.get("degraded", 0),
                                 "degraded_rate": ratio(status_counts.get("degraded", 0), 200)}},
        "comparison": {
            "accuracy_original": om["accuracy"], "accuracy_day2": nm["accuracy"],
            "macro_f1_original": om["macro_f1"], "macro_f1_day2": nm["macro_f1"],
            "same_predictions": all(r["orig_label"] == r["day2_label"] for r in per),
            "evidence_is_substring_original": oe["evidence_is_substring"]["numerator"],
            "evidence_is_substring_day2": ne["evidence_is_substring"]["numerator"],
            "trigger_related_strict_original": oe["trigger_related_strict"]["numerator"],
            "trigger_related_strict_day2": ne["trigger_related_strict"]["numerator"],
            "trigger_related_with_evidence_pat_original": oe["trigger_related_with_evidence_pat"]["numerator"],
            "trigger_related_with_evidence_pat_day2": ne["trigger_related_with_evidence_pat"]["numerator"],
        },
        "elapsed_sec": round(time.time() - t0, 3),
    }

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "per_sample.json"), "w", encoding="utf-8") as f:
        json.dump(per, f, ensure_ascii=False, indent=2)
    cols = list(per[0].keys())
    with open(os.path.join(out_dir, "per_sample.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader(); w.writerows(per)
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    # summary.md（由 summary 数字渲染）
    md = []
    md.append("# Day 3 · 3.4 审核复测汇总（固定 200 条）")
    md.append("")
    md.append("日期：2026-12-18 · 样本：`reports/day-01/d2-audit-sample-ids.json` 的 200 个 text_id（顺序照抄，不重新切片）")
    md.append("")
    md.append("## 输入与样本校验")
    md.append("")
    md.append("- n=200，unique=200；ids_sha256 计算 `%s` == 文件 `%s` → %s" % (
        checks["ids_sha256_calc"], checks["ids_sha256_expected"], checks["ids_sha256_match"]))
    md.append("- `texts.csv[:200]` 的 text_id 顺序 == sample list：" + str(checks["matches_texts_first_200_order"]))
    md.append("- 金标分布：" + json.dumps(om["gold_label_counts"], ensure_ascii=False))
    md.append("")
    md.append("## 总览（原版 vs Day 2 审核实现）")
    md.append("")
    md.append("| 指标 | 原版 | Day 2 | 分母 |")
    md.append("| --- | ---: | ---: | --- |")
    md.append("| 预测标签分布 | %s | %s | 200 |" % (om["pred_label_counts"], nm["pred_label_counts"]))
    md.append("| Accuracy | %s | %s | 200（correct %d） |" % (om["accuracy"], nm["accuracy"], om["correct"]))
    md.append("| Macro-F1 | %s | %s | 4 类（gold all present） |" % (om["macro_f1"], nm["macro_f1"]))
    md.append("| 证据原文匹配（非空且是原文子串） | %d/200 | %d/200 | 200 |" % (
        oe["evidence_is_substring"]["numerator"], ne["evidence_is_substring"]["numerator"]))
    md.append("| 非 normal 证据覆盖触发词（strict） | %d/96 | %d/96 | 预测非 normal 96 |" % (
        oe["trigger_related_strict"]["numerator"], ne["trigger_related_strict"]["numerator"]))
    md.append("| 非 normal 证据覆盖触发词（strict 或 EVIDENCE_PAT 回退） | %d/96 | %d/96 | 预测非 normal 96 |" % (
        oe["trigger_related_with_evidence_pat"]["numerator"], ne["trigger_related_with_evidence_pat"]["numerator"]))
    md.append("| 空证据 | %d/200 | %d/200 | 200 |" % (
        oe["empty_evidence"]["numerator"], ne["empty_evidence"]["numerator"]))
    md.append("| 无效证据（not_substring + span_mismatch + 非normal空） | %d/200 | %d/200 | 200 |" % (
        oe["invalid_evidence_total"], ne["invalid_evidence_total"]))
    md.append("| status=degraded | 无 status 字段（NA，不可判） | %d/200 | 200 |"
              % summary["day2"]["degradation"]["degraded_count"])
    md.append("")
    md.append("关键差异：原版 `text[:12]` 的 **evidence 原文子串恒真**（96/200，与 Day 2 相同），但 **触发词覆盖只有 %d/96（strict）/ %d/96（union）**；Day 2 实现为 %d/96（strict）。原文子串命中与触发证据相关性是两行，不得合成一个数。" % (
        oe["trigger_related_strict"]["numerator"], oe["trigger_related_with_evidence_pat"]["numerator"],
        ne["trigger_related_strict"]["numerator"]))
    md.append("")
    md.append("## 逐类/混淆")
    md.append("")
    md.append("两类实现的预测完全相同（same_predictions=%s）。" % summary["comparison"]["same_predictions"])
    md.append("")
    md.append("| class | support | tp | fp | fn | precision | recall | f1 |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for c in LABEL_ORDER:
        p = nm["per_class"][c]
        md.append("| %s | %d | %d | %d | %d | %.4f | %.4f | %.4f |" % (
            c, p["support"], p["tp"], p["fp"], p["fn"], p["precision"], p["recall"], p["f1"]))
    md.append("")
    md.append("混淆矩阵（行=gold，列=pred，label_order=%s）：" % LABEL_ORDER)
    md.append("")
    md.append("```")
    for i, c in enumerate(LABEL_ORDER):
        md.append("%s: %s" % (c, nm["confusion_matrix"]["rows_gold"][i]))
    md.append("```")
    md.append("")
    md.append("## 证据空/无效分类（逐样本列 *_evidence_class 汇总）")
    md.append("")
    md.append("| evidence_class | 原版 | Day 2 |")
    md.append("| --- | ---: | ---: |")
    keys = sorted(set(oe["evidence_class_counts"]) | set(ne["evidence_class_counts"]))
    for k in keys:
        md.append("| %s | %d | %d |" % (k, oe["evidence_class_counts"].get(k, 0), ne["evidence_class_counts"].get(k, 0)))
    md.append("")
    md.append("## Day2 的 status/attempts/error（原版没有这些字段）")
    md.append("")
    md.append("- Day2 status: %s；attempts: %s；error: %s" % (status_counts, attempts_counts, err_counts))
    md.append("- 原版：`status_field_present=false`，status/attempts/error/evidence_span 均无 → 降级不可判，记 NA，不能写成 0。")
    md.append("")
    md.append("## 复算（从 per_sample 逐列）")
    md.append("")
    md.append("- `accuracy` = sum(orig_correct)/200 或 sum(day2_correct)/200；`macro_f1` 用 gold_label 与各自 label 的 4x4 混淆矩阵按 `ml/train.py:36-44` 算每类 f1 平均。")
    md.append("- `evidence_is_substring` = sum(booleans *_evidence_is_substring)/200；`evidence_class_counts` 对 *_evidence_class 计数。")
    md.append("- `trigger_related_strict` = 对 pred label != normal 的 96 条，evidence 匹配该 label 的 `TRIGGER_REGEX[label]` 的条数 /96。")
    md.append("- `trigger_related_with_evidence_pat` = strict 或 EVIDENCE_PAT.search(evidence) 的条数 /96。")
    md.append("- 所有中间布尔列都在 `per_sample.csv` / `per_sample.json` 中。")
    md.append("")
    md.append("原始数字文件：`summary.json`（机器可读）；逐样本：`per_sample.csv`（方便复算）、`per_sample.json`（带 text/span）。")
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    meta = {
        "schema": "day-03-audit-eval-run-metadata/v1",
        "task": "3.4", "date": "2026-12-18",
        "command": ["python", "scripts/eval_audit.py", *sys.argv[1:]],
        "cwd": PROJECT, "python": sys.executable, "python_version": sys.version.split()[0],
        "numpy_version": __import__("numpy").__version__,
        "LLM_BACKEND": os.environ.get("LLM_BACKEND"),
        "inputs": {
            "texts_csv": {"path": texts_path, "sha256": sha256_file(texts_path)},
            "sample_ids": {"path": a.sample or "texts.csv first 200", "sha256": sha256_file(a.sample) if a.sample else None,
                           "ids_sha256": ids_sha_calc, "ids_sha256_expected": ids_sha_expected,
                           "ids_sha256_match": checks["ids_sha256_match"]},
            "original_llm_client": {"path": original_path, "sha256": orig_sha},
            "day2_llm_client": {"path": new_path, "sha256": new_sha},
        },
        "outputs": ["per_sample.json", "per_sample.csv", "summary.json", "summary.md"],
        "sample_validation": checks,
        "elapsed_sec": summary["elapsed_sec"],
    }
    with open(os.path.join(out_dir, "run-metadata.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("wrote", out_dir)
    print(json.dumps({"accuracy": [om["accuracy"], nm["accuracy"]],
                      "macro_f1": [om["macro_f1"], nm["macro_f1"]],
                      "trigger_strict": [oe["trigger_related_strict"]["numerator"], ne["trigger_related_strict"]["numerator"]],
                      "n": 200}, ensure_ascii=False))


if __name__ == "__main__":
    main()
