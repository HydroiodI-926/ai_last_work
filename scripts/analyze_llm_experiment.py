#!/usr/bin/env python3
"""从已保存的审核实验明细派生分层指标，不重新调用模型、不修改原始结果。"""
import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_llm_experiment import classification_metrics  # noqa: E402


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metrics(rows):
    evidence = sum(bool(r["evidence"]) and r["evidence_in_text"] for r in rows)
    nonnormal = [r for r in rows if r["pred"] != "normal"]
    strict = sum(bool(r["strict_trigger_hit"]) for r in nonnormal)
    return {
        "n": len(rows),
        **classification_metrics(rows),
        "evidence_in_text": {"numerator": evidence, "denominator": len(rows),
                             "rate": round(evidence / len(rows), 6) if rows else None},
        "strict_trigger_coverage": {"numerator": strict, "denominator": len(nonnormal),
                                    "rate": round(strict / len(nonnormal), 6) if nonnormal else None},
        "empty_evidence": sum(r["evidence"] == "" for r in rows),
        "status": dict(sorted(collections.Counter(r["status"] for r in rows).items())),
        "attempts": dict(sorted(collections.Counter(str(r["attempts"]) for r in rows).items())),
        "error": dict(sorted(collections.Counter(str(r["error"]) for r in rows).items())),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("result_dir", type=Path)
    args = ap.parse_args()
    out = args.result_dir if args.result_dir.is_absolute() else ROOT / args.result_dir
    rows = json.loads((out / "per_sample.json").read_text(encoding="utf-8"))
    with (ROOT / "data" / "texts.csv").open(encoding="utf-8-sig", newline="") as f:
        source = {r["text_id"]: r for r in csv.DictReader(f)}
    for row in rows:
        row["label_source"] = source[row["text_id"]]["label_source"]
    analysis = {
        "schema": "llm-moderation-derived-analysis/v1",
        "derived_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(),
        "source_directory": str(out),
        "source_per_sample_sha256": sha256(out / "per_sample.json"),
        "source_summary_sha256": sha256(out / "summary.json"),
        "groups": {},
    }
    for group in ["all", "groupA", "groupB"]:
        selected = rows if group == "all" else [r for r in rows if r["label_source"] == group]
        analysis["groups"][group] = {
            "system_all": metrics(selected),
            "real_ok_only": metrics([r for r in selected if r["status"] == "ok"]),
            "degraded_only": metrics([r for r in selected if r["status"] == "degraded"]),
        }
    (out / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    lines = [
        "# 审核实验分层派生分析", "",
        "本文件只从 `per_sample.json` 和 `data/texts.csv` 派生统计，不重新调用模型。",
        "`system_all` 包含规则降级；`real_ok_only` 仅包含真实后端通过全部契约校验的响应。", "",
        "| 分组 | 口径 | n | Accuracy | Macro-F1 | 原文证据 | strict覆盖 | 空证据 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for group in ["all", "groupA", "groupB"]:
        for kind in ["system_all", "real_ok_only", "degraded_only"]:
            m = analysis["groups"][group][kind]
            if not m["n"]:
                continue
            lines.append(
                f"| {group} | {kind} | {m['n']} | {m['accuracy']:.6f} | {m['macro_f1']:.6f} | "
                f"{m['evidence_in_text']['numerator']}/{m['evidence_in_text']['denominator']} | "
                f"{m['strict_trigger_coverage']['numerator']}/{m['strict_trigger_coverage']['denominator']} | "
                f"{m['empty_evidence']} |"
            )
    lines += ["", "注意：groupB 仅16条且存在文本与金标来源不一致的历史问题，不能据此推断普遍模型能力。"]
    (out / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(analysis["groups"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
