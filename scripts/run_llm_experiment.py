#!/usr/bin/env python3
"""可追溯的大模型审核实验；不覆盖 reports/llm.json 或既有后端结果。

示例：
  python scripts/run_llm_experiment.py --backend mock --out reports/llm/day-06-mock
  python scripts/run_llm_experiment.py --backend spark --smoke --require-ok --out reports/llm/day-06-spark-smoke
  python scripts/run_llm_experiment.py --backend spark --out reports/llm/day-06-spark

真实后端的 API Key 只从环境变量读取，不出现在命令、日志或结果文件中。
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import data as data_loader  # noqa: E402
import llm_client  # noqa: E402

SCHEMA = "llm-moderation-experiment/v1"
SMOKE_TEXTS = [
    ("smoke01", "今晚七点图书馆自习", "normal"),
    ("smoke02", "校园代写作业加微信", "ad"),
    ("smoke03", "你的手机号发我", "privacy"),
    ("smoke04", "你这脑子有问题吧", "abuse"),
    ("smoke05", "今天天气不错", "normal"),
]


def sha256(path):
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def git_commit():
    try:
        p = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                           capture_output=True, check=True)
        return p.stdout.strip()
    except Exception:
        return None


def span_ok(text, result):
    evidence = result["evidence"]
    span = result["evidence_span"]
    if not evidence:
        return span is None
    if (not isinstance(span, list) or len(span) != 2 or
            not all(isinstance(v, int) and not isinstance(v, bool) for v in span)):
        return False
    start, end = span
    return 0 <= start < end <= len(text) and text[start:end] == evidence


def classification_metrics(rows):
    n = len(rows)
    accuracy = sum(r["gold"] == r["pred"] for r in rows) / n if n else 0.0
    f1s = []
    per_label = {}
    for label in sorted({r["gold"] for r in rows}):
        tp = sum(r["gold"] == label and r["pred"] == label for r in rows)
        fp = sum(r["gold"] != label and r["pred"] == label for r in rows)
        fn = sum(r["gold"] == label and r["pred"] != label for r in rows)
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(f1)
        per_label[label] = {"tp": tp, "fp": fp, "fn": fn,
                            "precision": round(precision, 6),
                            "recall": round(recall, 6), "f1": round(f1, 6)}
    return {"accuracy": round(accuracy, 6),
            "macro_f1": round(sum(f1s) / len(f1s), 6) if f1s else 0.0,
            "per_label": per_label}


def summarize(rows, elapsed_sec, calls):
    evidence_in_text = sum(bool(r["evidence"]) and r["evidence_in_text"] for r in rows)
    nonnormal = [r for r in rows if r["pred"] != "normal"]
    strict = sum(bool(r["strict_trigger_hit"]) for r in nonnormal)
    empty_by_label = collections.Counter(r["pred"] for r in rows if r["evidence"] == "")
    return {
        "n": len(rows),
        **classification_metrics(rows),
        "evidence_in_text": {"numerator": evidence_in_text, "denominator": len(rows),
                             "rate": round(evidence_in_text / len(rows), 6) if rows else 0.0},
        "strict_trigger_coverage": {
            "numerator": strict, "denominator": len(nonnormal),
            "rate": round(strict / len(nonnormal), 6) if nonnormal else None,
            "definition": "预测非normal；证据为原文子串且覆盖该标签触发规则",
        },
        "empty_evidence": {"count": sum(empty_by_label.values()),
                           "by_predicted_label": dict(sorted(empty_by_label.items()))},
        "status": dict(sorted(collections.Counter(r["status"] for r in rows).items())),
        "attempts": dict(sorted(collections.Counter(str(r["attempts"]) for r in rows).items())),
        "error": dict(sorted(collections.Counter(str(r["error"]) for r in rows).items())),
        "span_invalid_or_mismatch": sum(not r["span_ok"] for r in rows),
        "elapsed_sec": round(elapsed_sec, 3),
        "chat_calls": calls,
    }


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_summary_md(path, metadata, summary):
    lines = [
        "# 大模型审核实验结果", "",
        f"- 实际后端：`{metadata['backend']}`",
        f"- 实际模型：`{metadata['model']}`",
        f"- 接口地址：`{metadata['base_url'] or '（mock无网络地址）'}`",
        f"- 样本数：{summary['n']}；退出状态：{metadata['run_status']}",
        f"- Accuracy：{summary['accuracy']}",
        f"- Macro-F1：{summary['macro_f1']}",
        f"- 证据原文子串：{summary['evidence_in_text']['numerator']}/{summary['evidence_in_text']['denominator']}",
        f"- 非normal证据strict覆盖：{summary['strict_trigger_coverage']['numerator']}/{summary['strict_trigger_coverage']['denominator']}",
        f"- 空证据：{summary['empty_evidence']['count']}/{summary['n']}",
        f"- status分布：`{json.dumps(summary['status'], ensure_ascii=False)}`",
        f"- attempts分布：`{json.dumps(summary['attempts'], ensure_ascii=False)}`",
        f"- error分布：`{json.dumps(summary['error'], ensure_ascii=False)}`",
        f"- evidence_span越界/不匹配：{summary['span_invalid_or_mismatch']}",
        f"- chat调用次数：{summary['chat_calls']}；耗时：{summary['elapsed_sec']}s", "",
        "Accuracy/Macro-F1、原文子串和strict触发覆盖是三类不同指标，不能合并。",
        "degraded结果来自确定性离线规则，不计为真实模型成功响应。",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default=os.getenv("LLM_BACKEND", "mock"))
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--smoke", action="store_true", help="使用交接文档的5条通路样本")
    ap.add_argument("--require-ok", action="store_true", help="任一样本degraded时退出2")
    ap.add_argument("--resume", action="store_true", help="从per_sample.jsonl断点续跑")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    if not args.smoke and not 1 <= args.limit <= 200:
        ap.error("--limit 必须在1–200之间，固定全量实验使用200")
    if args.backend != "mock" and args.backend not in ("local", "ollama") and not os.getenv("LLM_API_KEY"):
        ap.error("真实后端需要先在进程环境中设置 LLM_API_KEY；不要把密钥写入命令或文件")
    if args.backend == "spark" and (os.getenv("LLM_THINKING", "").strip().lower()
                                    not in ("0", "false", "off", "no", "disabled")):
        ap.error("Spark实验必须设置 LLM_THINKING=0，避免思考耗尽max_tokens")

    out = args.out if args.out.is_absolute() else ROOT / args.out
    checkpoint = out / "per_sample.jsonl"
    rows = []
    if out.exists():
        if not args.resume:
            ap.error(f"输出目录已存在，拒绝覆盖：{out}；如需断点续跑使用 --resume")
        if checkpoint.exists():
            with checkpoint.open(encoding="utf-8") as f:
                rows = [json.loads(line) for line in f if line.strip()]
    else:
        out.mkdir(parents=True)

    cli = llm_client.LLMClient(backend=args.backend)
    if args.smoke:
        texts = [{"text_id": i, "text": t, "label": gold} for i, t, gold in SMOKE_TEXTS]
        sample_kind = "five-smoke-texts"
    else:
        texts = data_loader.load_all(str(ROOT / "data"))["texts"][:args.limit]
        sample_kind = f"data/texts.csv[:{args.limit}]"
    if len(rows) > len(texts):
        ap.error("断点行数大于本次样本数，请更换输出目录")
    sample_file = ROOT / "reports" / "day-01" / "d2-audit-sample-ids.json"
    started = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    command = " ".join([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
    metadata = {
        "schema": SCHEMA,
        "backend": cli.backend,
        "model": cli.model,
        "base_url": cli.base_url,
        "is_mock": cli.is_mock,
        "thinking": cli.thinking or "default",
        "timeout_sec": cli.timeout,
        "sample_kind": sample_kind,
        "sample_n": len(texts),
        "sample_ids_sha256": sha256(sample_file),
        "texts_csv_sha256": sha256(ROOT / "data" / "texts.csv"),
        "git_commit": git_commit(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "command_without_secrets": command,
        "started_at": started.isoformat(),
        "random_seed": "不适用；审核请求temperature=0.2，外部模型仍可能非确定",
        "run_status": "running",
    }
    write_json(out / "run_metadata.json", metadata)
    t0 = time.perf_counter()
    failure = None
    try:
        with checkpoint.open("a", encoding="utf-8") as f:
            for index, item in enumerate(texts[len(rows):], start=len(rows) + 1):
                result = cli.moderate(item["text"])
                evidence = result["evidence"]
                in_text = bool(evidence) and evidence in item["text"]
                is_nonnormal = result["label"] != "normal"
                row = {
                    "text_id": item["text_id"], "text": item["text"], "gold": item["label"],
                    "pred": result["label"], "confidence": result["confidence"],
                    "evidence": evidence, "evidence_span": result["evidence_span"],
                    "status": result["status"], "attempts": result["attempts"],
                    "error": result["error"], "span_ok": span_ok(item["text"], result),
                    "evidence_in_text": in_text,
                    "strict_trigger_hit": (in_text and llm_client._covers_trigger(result["label"], evidence)
                                           if is_nonnormal else None),
                }
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                print(f"[{index}/{len(texts)}] {item['text_id']} status={row['status']} "
                      f"attempts={row['attempts']} pred={row['pred']}", flush=True)
    except Exception as exc:
        failure = f"{type(exc).__name__}: {exc}"
        metadata["run_status"] = "failed"
        metadata["failure_type_and_message"] = failure
        write_json(out / "run_metadata.json", metadata)
        raise

    elapsed = time.perf_counter() - t0
    summary = summarize(rows, elapsed, cli.calls)
    metadata["run_status"] = "completed"
    metadata["completed_at"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()
    metadata["exit_code"] = 2 if args.require_ok and summary["status"].get("degraded", 0) else 0
    write_json(out / "run_metadata.json", metadata)
    write_json(out / "per_sample.json", rows)
    write_json(out / "summary.json", summary)
    write_summary_md(out / "summary.md", metadata, summary)
    print(json.dumps({"out": str(out), "backend": cli.backend, "model": cli.model,
                      **{k: summary[k] for k in ("n", "accuracy", "macro_f1", "status",
                                                "attempts", "error", "span_invalid_or_mismatch")}},
                     ensure_ascii=False, indent=2))
    if metadata["exit_code"]:
        raise SystemExit(metadata["exit_code"])


if __name__ == "__main__":
    main()
