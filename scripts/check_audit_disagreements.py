#!/usr/bin/env python3
"""只读复核冻结 D2 语料的 mock 分歧。默认打印 JSON，--check 对照仓库汇总。"""
import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "ml"))
from experiment_classification import LABEL_TEMPLATES, normalize_template  # noqa: E402
from eval_audit import TRIGGER_REGEX, EVIDENCE_PAT  # noqa: E402

INTENT = {t: label for label, templates in LABEL_TEMPLATES.items() for t in templates}
REFERENCE = ROOT / "reports/llm/mock_disagreements.json"


def baseline_decision(text):
    """复现 4ef1e04 的固定规则和证据，后续网页改进不回写历史基线。"""
    for label, pattern in TRIGGER_REGEX.items():
        hit = pattern.search(text)
        if hit:
            for phrase in EVIDENCE_PAT.finditer(text):
                if pattern.search(phrase.group()):
                    return label, phrase.group()
            return label, hit.group()
    return "normal", ""


def summarize(rows, test_indices):
    """两个范围均从第 0 行起算，同文异标也只在当前范围内统计。"""
    labels = defaultdict(set)
    disagreements = set()
    different_texts = set()
    rule_templates = Counter()
    rule_only = label_only = both = same_both = 0
    for i, row in enumerate(rows):
        text, label, pred = row["text"], row["label"], row["pred"]
        labels[text].add(label)
        template = normalize_template(text)
        intent = INTENT[template]
        expected_source = "groupA" if label == intent else "groupB"
        if row["label_source"] != expected_source:
            raise ValueError(f"{row['text_id']} 的来源与生成机制不符")

        if pred == label:
            if pred != intent:
                same_both += 1
            continue
        disagreements.add(i)
        different_texts.add(text)
        if pred != intent:
            rule_templates[template] += 1
        if label == intent:
            rule_only += 1
        elif pred == intent:
            label_only += 1
        else:
            both += 1

    conflicts = {text for text, values in labels.items() if len(values) > 1}
    return {
        "rows": len(rows),
        "unique_texts": len(labels),
        "groupB_rows": sum(r["label_source"] == "groupB" for r in rows),
        "multi_label_texts": len(conflicts),
        "multi_label_rows": sum(r["text"] in conflicts for r in rows),
        "disagreements": {
            "rows": len(disagreements),
            "unique_texts": len(different_texts),
            "rule_only_deviates": rule_only,
            "original_label_only_deviates": label_only,
            "both_deviate": both,
            "rule_deviations_by_template": dict(rule_templates.most_common()),
            "lr_test_overlap": len(disagreements & test_indices),
        },
        "agreements_both_deviate": same_both,
    }


def compute():
    source = "data/texts.csv"
    split_path = "reports/hparam/lr/split.json"
    raw = (ROOT / source).read_text(encoding="utf-8")  # 统一换行，保留 CSV 原行序
    rows = list(csv.DictReader(io.StringIO(raw)))
    split = json.loads((ROOT / split_path).read_text(encoding="utf-8"))
    test_indices = set(split["test_idx"])
    if (len(rows) != split["texts_n"] or len(test_indices) != split["n_test_sealed"]
            or not test_indices.issubset(range(len(rows)))):
        raise ValueError("语料行数或 LR 测试索引与冻结划分不符")
    for row in rows:
        row["pred"], _ = baseline_decision(row["text"])
    return {
        "source": source,
        "source_sha256_lf": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "generation_seed": 20260101,
        "backend": "mock",
        "reference": "按生成句式意图归因，仅供事后诊断，不能视为人工金标。",
        "groupB": "生成器抽取其他类别句式替换文本，保留原标签。",
        "lr_split": split_path,
        "lr_test_rows": len(test_indices),
        "all": summarize(rows, test_indices),
        "first_200": summarize(rows[:200], test_indices),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="复算并核对已保存的 JSON")
    args = parser.parse_args()
    summary = compute()
    if args.check:
        if summary != json.loads(REFERENCE.read_text(encoding="utf-8")):
            sys.exit("复算结果与 reports/llm/mock_disagreements.json 不一致")
        print("OK reports/llm/mock_disagreements.json")
    else:
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
