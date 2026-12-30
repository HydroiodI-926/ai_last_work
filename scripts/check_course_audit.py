"""正式审核只读核验。仅依赖原 D2，不读扩展样本或扩展权重。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from compare_audit import read_csv, read_json, metrics, baseline_decision
import audit_generalization as ag
from data import train_test_split
from llm_client import LLMClient, offline_decision
from supervised import LogisticRegression
from train_audit import design_matrix, make_model

OUTPUT = ROOT / "reports/llm/course_check.json"
CUTS = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


def perturb(text, kind):
    if kind == "original":
        return text
    if kind == "separated":
        return "·".join(text)
    if kind == "layout":
        # 保留顺序，英文和数字换为全角，每三个字符多一个空格。
        chars = [chr(ord(c) + 0xfee0) if c.isascii() and c.isalnum() else c for c in text]
        return "".join((" " if i and i % 3 == 0 else "") + c for i, c in enumerate(chars))
    raise ValueError(kind)


def checked_prediction(client, text):
    result = client.moderate(text)
    ev, loc = result["evidence"], result["evidence_span"]
    if (result["status"] != "ok" or result["attempts"] != 1 or
            ((result["label"] != "normal") != bool(ev)) or
            (ev and (not loc or text[slice(*loc)] != ev)) or (not ev and loc is not None)):
        raise ValueError("实际审核状态或证据位置有误")
    return result["label"], ev


def compute():
    rows = read_csv("data/texts.csv")
    split = read_json("reports/hparam/lr/split.json")
    pool, test = train_test_split(list(range(len(rows))), 0.25, seed=7)
    fit, val = train_test_split(pool, 0.2, seed=20261217)
    for field, ids in [("train_pool_idx", pool), ("fit_idx", fit), ("val_idx", val), ("test_idx", test)]:
        if split[field] != ids:
            raise ValueError("原划分索引不匹配 " + field)
    if len(rows) != 900 or set(pool) & set(test) or set(fit) & set(val):
        raise ValueError("划分重叠或输入有变")
    # F 是额外的课内数据消融实验，只在内存里拟合，绝不加载 D 的模型。
    def train(ids, lr, l2):
        x, y, features = design_matrix([rows[i] for i in ids])
        clf = LogisticRegression(lr=lr, l2=l2, epochs=400).fit(x, y)
        return make_model(clf, features)

    def score(ids, fn):
        subset = [rows[i] for i in ids]
        return metrics([r["label"] for r in subset], [fn(r["text"]) for r in subset])

    grid = []
    for rate in (0.1, 0.5):
        for penalty in (0.0001, 0.01):
            m = train(fit, rate, penalty)
            for cut in CUTS:
                m["threshold"] = cut
                s = score(val, lambda t: ag.classify(t, offline_decision, m)[:2])
                grid.append(dict(lr=rate, l2=penalty, threshold=cut, correct=s["correct"],
                                 normal_blocked=s["normal_blocked"], risk_allowed=s["risk_allowed"],
                                 macro_f1=s["macro_f1"]))
    best = min(grid, key=lambda r: (r["normal_blocked"], -r["macro_f1"], -r["threshold"], r["lr"], r["l2"]))
    final = train(pool, best["lr"], best["l2"])
    final["threshold"] = best["threshold"]
    student = LLMClient(backend="mock")
    f = [ag.classify(r["text"], offline_decision, final) for r in rows]
    n = [checked_prediction(student, r["text"]) for r in rows]
    a = [baseline_decision(r["text"]) for r in rows]
    saved = read_json("reports/llm/day-06-mock/per_sample.json")
    if len(saved) != 200 or any((r["text_id"], r["text"], r["gold"], r["pred"]) !=
                                (rows[i]["text_id"], rows[i]["text"], rows[i]["label"], a[i][0])
                                for i, r in enumerate(saved)):
        raise ValueError("旧审核基线未复现")
    groups = {"validation": val, "test": test, "all": list(range(900)), "first_200": list(range(200))}
    for key in ("groupA", "groupB"):
        groups[key] = [i for i in range(200) if rows[i]["label_source"] == key]
    result = {}
    for group, ids in groups.items():
        expected = [rows[i]["label"] for i in ids]
        result[group] = {name: metrics(expected, [pred[i][:2] for i in ids])
                         for name, pred in [("A", a), ("N", n), ("F", f)] if group != "validation" or name != "F"}
        result[group]["n"] = len(ids)
        result[group]["different_N_F"] = sum(n[i][0] != f[i][0] for i in ids) if group != "validation" else None
    robust = {}
    # 同一批原始消息的格式压力测试。扰动不参与训练、规则修改或门槛选择。
    for kind in ("layout", "separated"):
        variants = [perturb(r["text"], kind) for r in rows[:200]]
        expected = [r["label"] for r in rows[:200]]
        robust[kind] = {}
        for method, before, fn in [("A", a, baseline_decision),
                                   ("N", n, lambda text: checked_prediction(student, text))]:
            after = [fn(text) for text in variants]
            result_row = metrics(expected, after)
            result_row["same_label"] = sum(x[0] == z[0] for x, z in zip(before, after))
            result_row["risk_evidence_located"] = sum(
                bool(ev) and ev in text for text, (_, ev) in zip(variants, after))
            robust[kind][method] = result_row
    return {
        "perturbations_first_200": robust,
        "input": "data/texts.csv", "sha256_lf": hashlib.sha256(
            (ROOT / "data/texts.csv").read_text(encoding="utf-8").encode("utf-8")).hexdigest(),
        "split": {"seed": 7, "validation_seed": 20261217, "fit": len(fit), "validation": len(val),
                  "refit": len(pool), "test": len(test), "first200_also_in_pool": len(set(pool) & set(range(200))),
                  "test_text_in_pool": sum(rows[i]["text"] in {rows[j]["text"] for j in pool} for i in test)},
        "A": "首轮关键词基线", "N": "默认离线语境规则与规范化，不读扩展权重",
        "F": "只用 D2 拟合并选参的分类补判对照，不接入 Web",
        "note": "复核既有开发结果，规则曾参考补充用例，固定 200 条和测试原文均与训练池有交叉。",
        "criterion": "验证集正常误拦升序、Macro-F1 降序、门槛降序、学习率和惩罚系数升序",
        "epochs": 400, "refit_features": len(final["weights"]), "selected": best, "grid": grid,
        "N_valid_risk_spans": sum(bool(p[1]) for p in n),
        "F_lr_used": sum(p[2] == "lr" for p in f), "scores": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    info = compute()
    if args.check:
        if info != json.loads(OUTPUT.read_text(encoding="utf-8")):
            sys.exit("课程版审核复核失败")
        print("OK", OUTPUT.relative_to(ROOT).as_posix())
        sample, whole = info["scores"]["first_200"], info["scores"]["all"]
        print(f"固定 {sample['n']} 条，A 一致 {sample['A']['correct']}，N 一致 {sample['N']['correct']}，"
              f"N 的 Macro-F1={sample['N']['macro_f1']:.6f}")
        print(f"全部 {whole['n']} 条，N 原文定位 {info['N_valid_risk_spans']}，"
              f"F 相比 N 改变 {whole['different_N_F']} 条")
    else:
        print(json.dumps(info, ensure_ascii=False, indent=2))
