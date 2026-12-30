#!/usr/bin/env python3
"""在新目录记录一次审核实验。旧版归档只读，不能与本次预测拼接。

  python scripts/run_llm_experiment.py --backend mock --out replay/mock
  python scripts/run_llm_experiment.py --backend mock --out replay/mock --resume

第二条只用于相同配置的未完成实验。无随机抽样，按实际输入的编号顺序计算摘要。
"""
import argparse
import collections
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import llm_client  # noqa: E402

SCHEMA = "llm-moderation-experiment/v2"
SMOKE_TEXTS = [
    ("smoke01", "今晚七点图书馆自习", "normal"),
    ("smoke02", "校园代写作业加微信", "ad"),
    ("smoke03", "你的手机号发我", "privacy"),
    ("smoke04", "你这脑子有问题吧", "abuse"),
    ("smoke05", "今天天气不错", "normal"),
]


def sha256_json(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_inputs(args):
    if args.smoke:
        return [{"text_id": k, "text": t, "label": y} for k, t, y in SMOKE_TEXTS], None
    # 从同一份内存快照取样、计算摘要，统一 Git 检出的 CRLF/LF。
    content = (ROOT / "data/texts.csv").read_bytes().replace(b"\r\n", b"\n")
    texts = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))[:args.limit]
    if len(texts) != args.limit or len({row["text_id"] for row in texts}) != len(texts):
        raise ValueError("固定样本数量不足或编号重复")
    return texts, hashlib.sha256(content).hexdigest()


def identity(cli, args, texts, csv_hash):
    files = ("scripts/run_llm_experiment.py", "ml/llm_client.py", "ml/audit_generalization.py")
    return {
        "schema": SCHEMA, "backend": cli.backend, "model": cli.model, "is_mock": cli.is_mock,
        "base_url": "" if cli.is_mock else cli.base_url,
        "thinking": cli.thinking or "default", "timeout_sec": cli.timeout,
        "temperature": None if cli.is_mock else 0.2, "random_seed": None,
        "generation_seed": None if args.smoke else 20260101,
        "sample_kind": "five-smoke-texts" if args.smoke else f"data/texts.csv[:{args.limit}]",
        "sample_n": len(texts), "sample_ids_sha256": sha256_json([r["text_id"] for r in texts]),
        "sample_sha256": sha256_json(texts), "texts_csv_sha256_lf": csv_hash,
        "implementation_sha256_lf": {
            name: hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in files},
        "require_ok": args.require_ok,
    }


def resume(out, expected, texts):
    """所有校验通过之前不写文件，也不发送审核请求。"""
    metadata_path = out / "run_metadata.json"
    checkpoint = out / "per_sample.jsonl"
    if (not metadata_path.is_file() or not checkpoint.is_file()
            or metadata_path.is_symlink() or checkpoint.is_symlink()):
        raise ValueError("缺少可续跑的元数据和逐条记录")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata["schema"] != SCHEMA:
        raise ValueError("旧版归档不可续跑，请使用新目录")
    if metadata["run_status"] not in ("running", "failed") or any(
            (out / name).exists() for name in ("summary.json", "summary.md", "per_sample.json")):
        raise ValueError("已存在完成回执，请保留原目录")
    for key, value in expected.items():
        if metadata[key] != value:
            raise ValueError(f"断点的 {key} 与本次配置不符")
    if metadata["identity_sha256"] != sha256_json(expected) or not metadata["run_id"]:
        raise ValueError("断点来源无法确认")
    rows = []
    with checkpoint.open(encoding="utf-8") as stream:
        for i, line in enumerate(stream):
            if i >= len(texts) or not line.endswith("\n"):
                raise ValueError("断点数量过多或末行不完整")
            row = json.loads(line)
            item = texts[i]
            if (row["run_id"] != metadata["run_id"] or
                    (row["text_id"], row["text"], row["gold"]) !=
                    (item["text_id"], item["text"], item["label"])):
                raise ValueError(f"第 {i + 1} 行并非本次样本的连续前缀")
            if (row["row_sha256"] != sha256_json({k: v for k, v in row.items() if k != "row_sha256"})
                    or not span_ok(item["text"], row) or row["pred"] not in llm_client.VALID_LABELS
                    or row["status"] not in ("ok", "degraded")
                    or type(row["attempts"]) is not int or not 1 <= row["attempts"] <= llm_client.MAX_ATTEMPTS
                    or not math.isfinite(row["elapsed_sec"]) or row["elapsed_sec"] < 0):
                raise ValueError(f"第 {i + 1} 行结果不完整或已改动")
            rows.append(row)
    return metadata, rows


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
        f"- 全部有效记录累计调用 {summary['chat_calls']} 次，审核耗时 {summary['elapsed_sec']} 秒。",
        f"- 有序样本编号 SHA-256 为 `{metadata['sample_ids_sha256']}`。",
        f"- 已续跑 {len(metadata['resumes'])} 次。耗时统计各条完成的审核，不包含中断等待。", "",
        "对照时先核对有序编号和样本摘要，再区分审核后端、实现版本与是否降级。"
        "课程版 mock 使用离线规则和规范化。外部后端输出可能跨次变化。", "",
        "Accuracy/Macro-F1、原文子串和strict触发覆盖是三类不同指标，不能合并。",
        "degraded结果来自确定性离线规则，不计为真实模型成功响应。",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default=os.getenv("LLM_BACKEND", "mock"))
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--smoke", action="store_true", help="使用交接文档的5条通路样本")
    ap.add_argument("--require-ok", action="store_true", help="任一样本degraded时退出2")
    ap.add_argument("--resume", action="store_true", help="只续跑相同配置的新版未完成实验")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    if not args.smoke and not 1 <= args.limit <= 200:
        ap.error("--limit 必须在1–200之间，固定全量实验使用200")
    if args.backend != "mock" and args.backend not in ("local", "ollama") and not os.getenv("LLM_API_KEY"):
        ap.error("真实后端需要先在进程环境中设置 LLM_API_KEY；不要把密钥写入命令或文件")
    if args.backend == "spark" and (os.getenv("LLM_THINKING", "").strip().lower()
                                    not in ("0", "false", "off", "no", "disabled")):
        ap.error("Spark实验必须设置 LLM_THINKING=0，避免思考耗尽max_tokens")

    out = args.out if args.out.is_absolute() else ROOT / args.out
    checkpoint = out / "per_sample.jsonl"
    if not args.resume and out.exists():
        ap.error("输出目录已存在，拒绝覆盖。未完成的同版实验可用 --resume")
    cli = llm_client.LLMClient(backend=args.backend, api_key="EMPTY" if args.backend == "mock" else None)
    texts, csv_hash = load_inputs(args)
    expected = identity(cli, args, texts, csv_hash)
    started = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    if args.resume:
        try:
            metadata, rows = resume(out, expected, texts)
        except (OSError, UnicodeError, TypeError, KeyError, json.JSONDecodeError):
            ap.error("断点损坏或字段不完整，保留原目录")
        except ValueError as error:
            ap.error(str(error))
        metadata["resumes"].append({"started_at": started.isoformat(), "prefix_n": len(rows)})
    else:
        rows = []
        metadata = {**expected, "run_id": uuid.uuid4().hex, "identity_sha256": sha256_json(expected),
                    "git_commit": git_commit(), "python": platform.python_version(),
                    "platform": platform.platform(), "started_at": started.isoformat(),
                    "resumes": [], "interruptions": []}
        out.mkdir(parents=True)
    metadata["run_status"] = "running"
    write_json(out / "run_metadata.json", metadata)
    try:
        with checkpoint.open("a" if args.resume else "x", encoding="utf-8") as f:
            for index, item in enumerate(texts[len(rows):], start=len(rows) + 1):
                t0 = time.perf_counter()
                result = cli.moderate(item["text"])
                elapsed = time.perf_counter() - t0
                evidence = result["evidence"]
                in_text = bool(evidence) and evidence in item["text"]
                is_nonnormal = result["label"] != "normal"
                row = {
                    "run_id": metadata["run_id"], "elapsed_sec": round(elapsed, 9),
                    "text_id": item["text_id"], "text": item["text"], "gold": item["label"],
                    "pred": result["label"], "confidence": result["confidence"],
                    "evidence": evidence, "evidence_span": result["evidence_span"],
                    "status": result["status"], "attempts": result["attempts"],
                    "error": result["error"], "span_ok": span_ok(item["text"], result),
                    "evidence_in_text": in_text,
                    "strict_trigger_hit": (in_text and llm_client._covers_trigger(result["label"], evidence)
                                           if is_nonnormal else None),
                }
                row["row_sha256"] = sha256_json(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                rows.append(row)
                print(f"[{index}/{len(texts)}] {item['text_id']} status={row['status']} "
                      f"attempts={row['attempts']} pred={row['pred']}", flush=True)
    except (Exception, KeyboardInterrupt) as exc:
        metadata["run_status"] = "failed"
        metadata["interruptions"].append({"type": type(exc).__name__, "prefix_n": len(rows)})
        write_json(out / "run_metadata.json", metadata)
        raise

    summary = summarize(rows, sum(row["elapsed_sec"] for row in rows), sum(row["attempts"] for row in rows))
    metadata["run_status"] = "completed"
    metadata["completed_at"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()
    metadata["exit_code"] = 2 if args.require_ok and summary["status"].get("degraded", 0) else 0
    write_json(out / "per_sample.json", rows)
    write_json(out / "summary.json", summary)
    write_summary_md(out / "summary.md", metadata, summary)
    write_json(out / "run_metadata.json", metadata)
    print(json.dumps({"out": str(out), "backend": cli.backend, "model": cli.model,
                      **{k: summary[k] for k in ("n", "accuracy", "macro_f1", "status",
                                                "attempts", "error", "span_invalid_or_mismatch")}},
                     ensure_ascii=False, indent=2))
    if metadata["exit_code"]:
        raise SystemExit(metadata["exit_code"])


if __name__ == "__main__":
    main()
