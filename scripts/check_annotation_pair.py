"""从两份标注记录按编号对齐 93 种原文。按首次标签复算一致率和非加权 Cohen’s κ。"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

if __package__:
    from .label_agreement import LABELS, cohen_kappa
else:
    from label_agreement import LABELS, cohen_kappa

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/label_agreement"
REVIEW = BASE / "review"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keyed(rows, count, source):
    result = {}
    for row in rows:
        key = row.get("text_id") or ""
        require(re.fullmatch(r"t[0-9]{4}", key), f"{source} 存在无效编号")
        require(key not in result, f"{source} 编号重复 {key}")
        require(None not in row and all(row.values()), f"{source} 存在空值或额外列 {key}")
        for field, value in row.items():
            if field.endswith("label"):
                require(value in LABELS, f"{source} 标签无效 {key}")
        result[key] = row
    require(len(result) == count, f"{source} 应有 {count} 行，实际为 {len(result)} 行")
    return result


def read_rows(path, fields, count):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        require(reader.fieldnames == fields, f"{path.name} 列名不符")
        return keyed(reader, count, path.name)


def digest(rows, fields):
    """按编号排序，忽略文件头、行尾和行序差异。"""
    content = "".join(",".join([key] + [rows[key][f] for f in fields]) + "\n" for key in sorted(rows))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def representatives(canonical, blind, historical):
    # 原 blind_input 顺序等于课程 D2 前 200 行。用冻结顺序确定首次出现，
    # 即使任一盲标文件改了行序，仍按 ID 找到同一行。
    ids = list(canonical)[:200]
    require(set(ids) == blind.keys() == historical.keys(), "固定 200 个编号不一致")
    grouped = {}
    for key in ids:
        text = blind[key]["text"]
        require(text == canonical[key]["text"], f"原文与固定编号不符 {key}")
        grouped.setdefault(text, []).append(key)
    require(len(grouped) == 93, "按完全相同原文分组后数量不符")
    result = {}
    for members in grouped.values():
        first = members[0]
        require(len({historical[k]["label"] for k in members}) == 1, f"第一份标注同文异标 {first}")
        result[first] = members
    return result


def statistics(reference, decisions):
    require(reference.keys() == decisions.keys(), "参与统计的编号集合不同")
    ids = sorted(reference)
    left = [reference[k] for k in ids]
    right = [decisions[k] for k in ids]
    observed, expected, kappa = cohen_kappa(left, right)
    matrix = {a: {b: 0 for b in LABELS} for a in LABELS}
    for a, b in zip(left, right):
        matrix[a][b] += 1
    disagreements = [k for k in ids if reference[k] != decisions[k]]
    return {"n": len(ids), "agreement_count": len(ids) - len(disagreements),
            "agreement_rate": round(observed, 6), "expected_agreement": round(expected, 6),
            "cohen_kappa": None if kappa is None else round(kappa, 6),
            "disagreement_ids": disagreements, "confusion_matrix": matrix}


def pair(canonical, blind, historical, initial):
    groups = representatives(canonical, blind, historical)
    require(initial.keys() == groups.keys(), "初标未完全覆盖代表编号")
    reference = {k: historical[k]["label"] for k in groups}
    first = {k: initial[k]["label"] for k in groups}
    # 只有标签和匿名编号参与摘要。即使两行互换标签后总分没变，也能发现串号。
    snapshot = {"historical_a": digest(historical, ["label"]), "initial": digest(initial, ["label"])}
    return {
        "schema": "annotation-pair/v1",
        "rows_before_deduplication": len(blind),
        "sha256_by_id": snapshot,
        "initial": statistics(reference, first),
        "pairs": [{"text_id": k, "duplicate_ids": groups[k][1:],
                   "historical_a": reference[k], "initial": first[k]} for k in groups],
    }


def compute():
    data = read_rows(ROOT / "data/texts.csv", ["text_id", "text", "label", "label_source"], 900)
    blind = read_rows(BASE / "blind_input.csv", ["text_id", "text"], 200)
    # 第一份按原始 200 行保存，第二份每种原文一行。先核对同文组再按代表编号配对。
    a = read_rows(BASE / "blind_template_A.csv", ["text_id", "label"], 200)
    first = read_rows(REVIEW / "initial.csv", ["text_id", "label"], 93)
    return pair(data, blind, a, first)


def check_snapshot(report, saved):
    require(report["sha256_by_id"] == saved["sha256_by_id"], "两份初标的编号及标签有变化")
    require(report == saved, "配对明细或统计与存档不一致")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="逐项核对匿名存档，不写回文件")
    args = parser.parse_args()
    try:
        report = compute()
        if args.check:
            check_snapshot(report, json.loads((REVIEW / "paired.json").read_text(encoding="utf-8")))
            print("已按原文合并 200 行，与第二份标注按代表编号配对，93 种消息各计一次。")
            row = report["initial"]
            print(f"OK initial {row['agreement_count']}/{row['n']} kappa={row['cohen_kappa']}")
        else:
            print(json.dumps(report, indent=2))
    except (OSError, csv.Error, UnicodeError, KeyError, TypeError):
        sys.exit("配对材料缺失或格式异常")
    except ValueError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
