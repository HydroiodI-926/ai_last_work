"""离线重放表 19 保存的结果，只校验存档和当前规则的差异，绝不调用外部模型。"""
import argparse
import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "scripts")]
from audit_history import load_client
from eval_audit import TRIGGER_REGEX
import llm_client

OUT = ROOT / "reports/report_checks/spark_history.json"


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf8"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def replay():
    old, ref, digest = load_client("spark")
    old_cli = old.LLMClient(backend="mock", api_key="EMPTY")
    current = llm_client.LLMClient(backend="mock", api_key="EMPTY")
    with (ROOT / "data/texts.csv").open(encoding="utf8", newline="") as stream:
        messages = list(csv.DictReader(stream))[:200]
    cloud = read("reports/llm/day-06-spark/per_sample.json")
    rules = read("reports/llm/day-06-mock/per_sample.json")
    check(len(messages) == len(cloud) == len(rules) == 200, "样本数不一致")
    rejected, changed = [], []
    ok = fallback = risk = common = lexical = today = 0
    with patch.object(llm_client, "_post_json", side_effect=AssertionError("只允许离线校验")) as network:
        for source, response, baseline in zip(messages, cloud, rules, strict=True):
            uid, text = source["text_id"], source["text"]
            for saved in (response, baseline):
                check((saved["text_id"], saved["text"], saved["gold"]) ==
                      (uid, text, source["label"]), "消息或标签错位 " + uid)
            decision = old_cli.moderate(text)
            for actual, key in (("label", "pred"), ("evidence", "evidence"), ("evidence_span", "evidence_span")):
                check(decision[actual] == baseline[key], "历史规则复算不符 " + uid)
            label, ev = response["pred"], response["evidence"]
            if label != "normal":
                risk += 1
                common += int(old._covers_trigger(label, ev))
                lexical += int(bool(TRIGGER_REGEX[label].search(ev)))
                today += int(llm_client._covers_trigger(label, ev))
            if response["status"] == "ok":
                ok += 1
                obj = {"label": label, "evidence": ev, "confidence": response["confidence"]}
                error, parsed = old._validate_candidate(text, obj)
                check(error is None and parsed[3] == response["evidence_span"], "旧校验不符 " + uid)
                code, _ = llm_client._validate_candidate(text, obj)
                if code:
                    rejected.append({"id": uid, "error": code})
            else:
                check(response["status"] == "degraded" and response["attempts"] == 3, "降级记录异常")
                fallback += 1
                prev = old_cli._degraded(text, response["attempts"], response["error"])
                check((prev["label"], prev["evidence"], prev["evidence_span"]) ==
                      (label, ev, response["evidence_span"]), "旧版降级结果不符 " + uid)
                now = current._degraded(text, response["attempts"], response["error"])
                if now["label"] != label:
                    changed.append(uid)
        network.assert_not_called()
    return {"archived_source": ref, "source_digest": digest, "n": len(messages),
            "correct": sum(r["pred"] == r["gold"] for r in cloud),
            "calls": sum(r["attempts"] for r in cloud), "accepted": ok, "fallback": fallback,
            "archived_risk": risk, "then_covered": common, "category_words": lexical,
            "today_covered_on_saved_risk": today, "would_retry": rejected,
            "different_fallback_labels": changed, "remote_calls_in_replay": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    opt = parser.parse_args()
    result = replay()
    if opt.check:
        check(result == read(OUT), "历史记录或当前规则对照有变化")
        print("OK 表 19 存档", result["correct"], "/", result["n"],
              "按当前规则仅复核已存字段，需重试", len(result["would_retry"]),
              "原降级组改判", len(result["different_fallback_labels"]))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
