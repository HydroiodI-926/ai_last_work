"""审核新措辞与格式扰动验证。冻结后评分，不在此脚本中训练或选参。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_audit import metrics, read_csv
import audit_generalization as ag
import llm_client as llm
from train_audit import inputs
from check_course_audit import perturb

ROOT = Path(__file__).resolve().parents[1]
HOLDOUT = "extensions/audit/cases/audit_generalization.csv"
PAIRS = "extensions/audit/cases/audit_contrasts.csv"
RESULT = ROOT / "reports/llm/audit_generalization.json"


# 二次语境核对只面向补判，不改写已有的强规则。要求能指出具体对象和动作。
_WARN = re.compile(r"勿|别(?:把|将|往|在|给|对|随意|随便|轻易|再)[^,。!?\n]{0,7}?(?:发|传|晒|透露|分享|公开|贴)|当心|谨防|建议|投诉|有人冒充|请大家|上当|诈骗|违法|违规|防骗")
_PRIVATE = re.compile(r"口令|密码|钥匙|门禁|身份证|手机|住址|邮箱|电话|取件|学号|病历|就诊|住院|诊断|确诊|户口|收入|补考|成绩|名单|账号|验证码|检验|寝室|单元|宿舍|地址")
_OFFER = re.compile(r"接活|接稿|接单|包过|代做|包改|优惠|促销|下单|订购|包邮|返现|折扣|私聊|私信|加我|找我|扫码|联系我|主页|本店|店里|套餐|试用|开团|抢购|报名|限时|名额|买.{1,5}送|赠送")
_MONEY = re.compile(r"价格|定金|收费|价钱|单价|报价|[零一二两三四五六七八九十百千\d]+(?:块钱|元|折|一份|一篇)|付[费款]|按.{1,5}算")
_PERSON = re.compile(r"你|他|她|这人|楼上|楼主|那位|那个|这种人|这帮|这群|某人")
_INSULT = re.compile(r"低能|脑残|废[物柴]|白痴|蠢|弱智|傻[瓜子逼]|智障|滚[开蛋出]|丢人|饭桶|闭嘴|没教养|不要脸|没素质|恶心|丑八怪|人渣|窝囊|草包|废人|小丑|败类|神经病|有毛病|没出息|一无是处|猪脑|废话连篇|不长眼|没长眼|狗东西|活该|丢脸")


def corroboration(text, row, label, score):
    """检查同一短语内的第二种证据。返回否决标记与可用的局部区间。"""
    if (label == "privacy" and _WARN.search(text)) or ("提醒" in row and "数值" not in row):
        return True, None
    if label == "privacy" and not (_PRIVATE.search(text) or
            {"行踪", "身份", "凭据", "数值"} & row.keys()):
        return True, None
    if label == "privacy" and "求助" in row and not ({"数值", "披露凭据", "私传"} & row.keys()):
        return True, None
    if label == "abuse" and "指物" not in row:
        first, second = _PERSON.search(text), _INSULT.search(text)
    elif label == "ad" and not ({"互助", "求助"} & row.keys()):
        first, second = _OFFER.search(text), _MONEY.search(text)
    else:
        return False, None
    if not first or not second or score < 0.5:
        return False, None
    a, b = min(first.start(), second.start()), max(first.end(), second.end())
    if b - a <= 28 and not re.search(r"[。!?\n]", text[a:b]):
        return False, (a, b)
    return False, None


def verdicts(text, baseline, deployed):
    b = baseline.moderate(text)
    d = deployed.moderate(text)
    norm = ag.classify(text, llm.offline_decision, use_lr=False)
    full = ag.classify(text, llm.offline_decision, use_lr=True)
    alternative = ag.classify(text, llm.offline_decision, use_lr=True, review=corroboration)
    for result in (b, d):
        start_end, ev = result["evidence_span"], result["evidence"]
        if result["status"] != "ok" or result["attempts"] != 1:
            raise ValueError("模拟审核异常")
        if result["label"] != "normal":
            if not ev or not start_end or text[slice(*start_end)] != ev:
                raise ValueError("风险证据切片错误")
        elif ev or start_end is not None:
            raise ValueError("正常项应无风险证据")
    if (d["label"], d["evidence"]) != full[:2]:
        raise ValueError("服务与模型判定不一致")
    if norm[0] != "normal" and not (norm[1] and norm[1] in text):
        raise ValueError("对照证据无法定位")
    if alternative[0] != "normal" and not (alternative[1] and alternative[1] in text):
        raise ValueError("二次检查的证据无法定位")
    return {"B": (b["label"], b["evidence"]), "N": norm[:2], "D": full[:2], "E": alternative[:2]}, full[2]


def evaluate(rows, kind, record=False):
    b = llm.LLMClient(backend="mock", context_only=True)
    d = llm.LLMClient(backend="mock", extended=True)
    labels = [r["label"] for r in rows]
    outputs = {"B": [], "N": [], "D": [], "E": []}
    details = {}
    for r in rows:
        text = perturb(r["text"], kind)
        values, source = verdicts(text, b, d)
        for method, value in values.items():
            outputs[method].append(value)
        if record:
            details[r["case_id"]] = {k: v[0] for k, v in values.items()}
            details[r["case_id"]].update(source=source, evidence=values["D"][1])
    summary = {"n": len(rows)}
    for method, predictions in outputs.items():
        summary[method] = metrics(labels, predictions)
    return summary, details


def compute():
    rows = read_csv(HOLDOUT)
    _, dev, _ = inputs()
    d2 = read_csv("data/texts.csv")
    known = d2 + dev + read_csv("extensions/audit/train/audit_language.csv")
    keys = {ag.compact(r["text"])[0] for r in known}
    new = {ag.compact(r["text"])[0] for r in rows}
    if (len(rows) != 100 or len(new) != len(rows) or new & keys
            or len({r["case_id"] for r in rows}) != len(rows)):
        raise ValueError("留出数据出现重复或与已知语料重合")
    scores = {}
    details = {}
    for kind in ("original", "layout", "separated"):
        scores[kind], details[kind] = evaluate(rows, kind, record=True)
        if kind != "original":
            for method in ("B", "N", "D", "E"):
                scores[kind][method]["unchanged"] = sum(
                    v[method] == details["original"][key][method] for key, v in details[kind].items())
    for key, group in [("development", dev), ("d2_first_200", d2[:200]), ("d2_full", d2)]:
        scores[key] = evaluate(group, "original")[0]
    contrasts = read_csv(PAIRS)
    by_pair = {}
    for row in contrasts:
        group = by_pair.setdefault(row["pair_id"], [])
        group.append(row["label"])
        row["case_id"] = row["pair_id"] + "_" + row["label"]
    pair_texts = {ag.compact(r["text"])[0] for r in contrasts}
    if (len(by_pair) != 36 or len(pair_texts) != 72 or pair_texts & (keys | new)
            or any(len(v) != 2 or v.count("normal") != 1 for v in by_pair.values())):
        raise ValueError("成对用例不完整或与其他集合重复")
    scores["contrasts"], pair_predictions = evaluate(contrasts, "original", record=True)
    for method in ("B", "N", "D", "E"):
        scores["contrasts"][method]["pairs_correct"] = sum(
            all(pair_predictions[pid + "_" + y][method] == y for y in labels)
            for pid, labels in by_pair.items())
    audited = [ROOT / HOLDOUT, ROOT / PAIRS, ag.MODEL, Path(ag.__file__), Path(llm.__file__)]
    return {
        "scope": "D 在 100 条新消息上首次验证。E 根据其误拦再调整语境，另用 36 对合成消息检验。扰动只测试同一批消息的稳定性。",
        "labels": list(llm.VALID_LABELS),
        "methods": {"B": "原上下文规则", "N": "B 加文本规范化与局部语境排除",
                    "D": "N 加逻辑回归补判，需能定位正贡献的同类线索",
                    "E": "补判时再核对语境和风险对象，另允许双线索佐证"},
        "extension": "D",
        "course_default": "N",
        "threshold": ag.load_model()["threshold"],
        "sha256_lf": {p.relative_to(ROOT).as_posix(): hashlib.sha256(
            p.read_text(encoding="utf-8").encode()).hexdigest() for p in audited},
        "scores": scores,
        "original": details["original"],
        "paired": pair_predictions,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    run = compute()
    if args.check:
        if json.loads(RESULT.read_text(encoding="utf-8")) != run:
            sys.exit("审核验证与归档不同，检查代码、输入或模型版本")
        print("OK", RESULT.relative_to(ROOT).as_posix())
    else:
        print(json.dumps(run, ensure_ascii=False, indent=2))
