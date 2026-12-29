"""Day 6 / C01-C04 统一仓库验收脚本（函数级，不访问外网）。

运行：python reports/day-06/verify_c01_c04.py
输出：stdout JSON，并归档 reports/day-06/c01-c04-evidence.final.json。
"""
import json
import os
import platform
import subprocess
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = ROOT  # 单一仓库复现，不再依赖 ai_last_work-A/B 目录
sys.path.insert(0, os.path.join(B, "ml"))
sys.path.insert(0, B)

import numpy as np  # noqa: E402

import data as D  # noqa: E402
import recommend_service as RS  # noqa: E402
import llm_client as LC  # noqa: E402
import app.main as M  # noqa: E402

res = {"repo": "ai_last_work-unified", "case": "C01-C04",
       "git_commit": subprocess.check_output(["git", "-C", B, "rev-parse", "HEAD"], text=True).strip(),
       "python": sys.version.split()[0], "numpy": np.__version__, "os": platform.platform()}

d = D.load_all(os.path.join(B, "data"))
items = d["items"]
users = d["users"]
R = D.build_matrix(d["inter"], len(users), len(items))
ids = [it["item_id"] for it in items]
n_u, n_i = len(users), len(items)

# ---------------- C01：连续投稿后的有界曝光 ----------------
svc = RS.RecommendService(items, R, topk=30)
for n in range(1, 12):
    svc.add_item("投稿内容%02d" % n)
out25 = svc.recommend("u0025", 10)
ids25 = [x["item_id"] for x in out25]
dyn = [i for i in ids25 if i >= "i0%03d" % (n_i + 1)] if False else [i for i in ids25 if int(i[1:]) > n_i]
res["c01_u0025"] = {
    "top10_ids": ids25,
    "top10_scores": [x["score"] for x in out25],
    "latest_i0071_in_top10": "i0071" in ids25,
    "dynamic_slots": len(dyn),
    "personalized_slots": len(ids25) - len(dyn),
    "content_version": out25[0]["content_version"],
}

missing, over = [], []
for i in range(n_u):
    uid = "u%04d" % (i + 1)
    got = [x["item_id"] for x in svc.recommend(uid, 10)]
    if "i0071" not in got:
        missing.append(uid)
    nd = sum(1 for x in got if int(x[1:]) > n_i)
    if nd > RS.MAX_DYNAMIC_SLOTS:
        over.append([uid, nd])
res["c01_all_users"] = {"users": n_u, "missing_latest": missing,
                        "dynamic_slots_over_limit": over,
                        "max_dynamic_slots": RS.MAX_DYNAMIC_SLOTS}

Srow, _ = svc._score_and_s2(24)
seq = [svc._fallback_score(24, Srow, n) for n in range(11)]
old0 = round(max(float(Srow[j]) for j in range(n_i) if R[24, j] == 0) + 1.0, 4)
res["c01_fallback_score"] = {
    "seq": seq,
    "strictly_increasing": all(b > a for a, b in zip(seq, seq[1:])),
    "ordinal0_equals_old_impl": seq[0] == old0,
    "step": RS.DYNAMIC_SCORE_STEP,
}

# ---------------- C02：有历史但零贡献不再误报 ----------------
svc2 = RS.RecommendService(items, R, topk=30)
last = svc2.recommend("u0066", 25)[-1]
res["c02_u0066_k25_last"] = {
    "history_interactions": int(R[65].sum()),
    "item_id": last["item_id"],
    "score": last["score"],
    "reason": last["reason"],
    "reason_basis": last["reason_basis"],
    "misreports_no_history": "没有历史互动记录" in last["reason"],
}
misreport, zero_hits = [], []
for i in range(n_u):
    uid = "u%04d" % (i + 1)
    hist = int(R[i].sum())
    for x in svc2.recommend(uid, 25):
        if hist > 0 and "没有历史互动记录" in x["reason"]:
            misreport.append([uid, x["item_id"]])
        if "暂无正向相似贡献" in x["reason"]:
            zero_hits.append([uid, x["item_id"]])
res["c02_scan_k25"] = {"misreport_users_with_history": misreport,
                       "zero_contribution_items": len(zero_hits),
                       "zero_contribution_sample": zero_hits[:3]}
res["c02_u0320"] = {"history_interactions": int(R[319].sum()),
                     "reason": svc2.recommend("u0320", 1)[0]["reason"],
                     "source_item_id": svc2.recommend("u0320", 1)[0]["reason_basis"][0]["source_item_id"]}

# ---------------- C03：解释器/审核故障降级 ----------------
ref = [x["reason"] for x in RS.RecommendService(items, R, topk=30).recommend("u0025", 5)]


def boom(uid, title, reason):
    raise OSError("explain backend down")


got_exc = [x["reason"] for x in
           RS.RecommendService(items, R, topk=30, llm_explain=boom).recommend("u0025", 5)]
got_none = [x["reason"] for x in
            RS.RecommendService(items, R, topk=30, llm_explain=lambda u, t, r: None).recommend("u0025", 5)]
got_blank = [x["reason"] for x in
             RS.RecommendService(items, R, topk=30, llm_explain=lambda u, t, r: "   ").recommend("u0025", 5)]
res["c03_explain"] = {"identical_when_exception": got_exc == ref,
                      "identical_when_return_none": got_none == ref,
                      "identical_when_return_blank": got_blank == ref,
                      "items_checked": len(ref)}

net = {"calls": 0}


def dead(*a, **k):
    net["calls"] += 1
    raise OSError("network down")


client = LC.LLMClient(backend="local", base_url="http://127.0.0.1:9/v1")
with mock.patch.object(LC, "_post_json", side_effect=dead):
    aud = client.moderate("今晚七点图书馆自习，有人一起吗")
res["c03_audit"] = {"post_json_calls": net["calls"], "status": aud["status"],
                    "attempts": aud["attempts"], "error": aud["error"],
                    "label": aud["label"], "fields": sorted(aud.keys())}

# ---------------- C04：后端披露 + 证据位置可核对 ----------------
s = M.stats()
res["c04_stats"] = {k: s[k] for k in ("llm_backend", "llm_model", "llm_is_mock")}
llm = M.ENGINE["llm"]
rows = d["texts"]
bad, with_ev, with_span = [], 0, 0
for r in rows:
    t = r["text"]
    a = llm.moderate(t)
    ev, sp = a["evidence"], a["evidence_span"]
    if ev:
        with_ev += 1
    if sp is not None:
        with_span += 1
        ok = (isinstance(sp, list) and len(sp) == 2 and 0 <= sp[0] <= sp[1] <= len(t)
              and t[sp[0]:sp[1]] == ev)
        if not ok:
            bad.append(r["text_id"])
res["c04_evidence_span"] = {"texts": len(rows), "with_evidence": with_ev,
                            "with_span": with_span, "invalid_or_mismatch": bad}

# ---------------- 回归：基础项 top-10 与 S 矩阵逐位一致 ----------------
svc0 = RS.RecommendService(items, R, topk=30)
S2 = RS.masked_similarity(svc0.rec)
Sfull = svc0._score_matrix(S2)
mismatch = []
for i in range(n_u):
    exp = sorted([j for j in range(n_i) if R[i, j] == 0],
                 key=lambda j: (-round(float(Sfull[i, j]), 4), ids[j]))[:10]
    got = [int(x["item_id"][1:]) - 1 for x in svc0.recommend("u%04d" % (i + 1), 10)]
    if exp != got:
        mismatch.append(i + 1)
res["regression_top10"] = {"users_checked": n_u, "mismatch_users": mismatch}

reqs = [("u0025", 10), ("u0033", 5), ("u0225", 10), ("u0320", 10), ("u0066", 25)]
combos = []
for ce in (False, True):
    for be in (False, True):
        sv = RS.RecommendService(items, R, topk=30, cache_enabled=ce, batch_enabled=be)
        combos.append([sv.recommend(u, k) for u, k in reqs])
res["regression_g1_g2"] = {"requests": len(reqs),
                           "four_combinations_identical": all(c == combos[0] for c in combos)}

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "c01-c04-evidence.final.json")
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(res, handle, ensure_ascii=False, indent=2)
print(json.dumps(res, ensure_ascii=False, indent=2))
