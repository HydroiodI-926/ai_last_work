# -*- coding: utf-8 -*-
"""生成 3.5 的单条 / 批量响应样例（提案形状，按 docs/api.md §3.3–3.6 冻结语义）。

数值由 ai_last_work-B/data 的 ItemKNN（topk=30）实际矩阵算出（未实测计时，不是实验结果）。
用法（cwd = ai_last_work-B）:
    python reports/perf/make_samples.py
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "ml"))
import data as D  # noqa: E402
import recommend as RC  # noqa: E402


def build(d):
    n_u, n_i = len(d["users"]), len(d["items"])
    R = D.build_matrix(d["inter"], n_u, n_i)
    rec = RC.ItemKNN(topk=30).fit(R)
    S2 = rec.neighbors()
    # N03/N04 对齐 RecommendService：float64 精确累加，reason 用 N04 冻结文案
    S = R.astype(np.float64) @ S2.astype(np.float64)
    return R, rec, S, S2


def items_for_user(d, R, rec, S, S2, user_id, k=10, content_version=0):
    i = int(user_id[1:]) - 1
    cand = sorted(np.flatnonzero(R[i] == 0), key=lambda j: (
        -round(float(S[i, j]), 4), d["items"][j]["item_id"]))[:k]
    out = []
    for j in cand:
        it = d["items"][j]
        ks = [int(x) for x in np.where((R[i] > 0) & (S2[:, j] > 0))[0]]
        ks = sorted(ks, key=lambda x: (-float(S2[x, j]), d["items"][x]["item_id"]))
        basis = [{
            "type": "itemknn_similarity",
            "source_item_id": d["items"][x]["item_id"],
            "source_title": d["items"][x]["title"],
            "similarity": round(float(S2[x, j]), 4),
            "contribution": float(S2[x, j]),
        } for x in ks]
        top = ks[0]
        if len(ks) >= 2:
            reason = ("你互动过的《%s》等 %d 条历史内容与《%s》相似（最高相似度 %.4f），因此为你推荐。"
                      % (d["items"][top]["title"], len(ks), it["title"], float(S2[top, j])))
        else:
            reason = ("你互动过的《%s》与《%s》相似（相似度 %.4f），因此为你推荐。"
                      % (d["items"][top]["title"], it["title"], float(S2[top, j])))
        out.append({
            "item_id": it["item_id"], "title": it["title"], "category": it["category"],
            "score": round(float(S[i, j]), 4), "reason": reason,
            "reason_basis": basis, "content_version": content_version,
        })
    return out


def main():
    d = D.load_all(os.path.join(ROOT, "data"))
    R, rec, S, S2 = build(d)
    uid = "u0025"  # requests.json measure_users 之一（候选 26 个，过滤 R==0 后可取 10）
    items = items_for_user(d, R, rec, S, S2, uid, 10, 0)

    # 自检：每条 basis contribution 求和 ~= 未舍入 score（float64 精确累加，容差 1e-6）
    for it in items:
        j = next(x for x, row in enumerate(d["items"]) if row["item_id"] == it["item_id"])
        assert abs(sum(b["contribution"] for b in it["reason_basis"]) - float(S[int(uid[1:]) - 1, j])) <= 1e-6
        assert all(R[int(uid[1:]) - 1, j] == 0 for j in
                   [next(x for x, row in enumerate(d["items"]) if row["item_id"] == it["item_id"])])
    assert [x["score"] for x in items] == sorted([x["score"] for x in items], reverse=True)

    single = {
        "schema": "day-03-perf-single-response-sample/v1",
        "note": "固定 60 帖，近邻同分按帖子编号升序，单条查询的结果与依据。",
        "request": {"method": "GET", "path": "/api/recommend",
                    "query": {"user_id": uid, "k": 10}},
        "response": items,
    }
    with open(os.path.join(HERE, "single_response_sample.json"), "w", encoding="utf-8") as f:
        json.dump(single, f, ensure_ascii=False, indent=2)

    requests_batch = [
        {"request_id": "b001", "user_id": "u0025", "k": 10},
        {"request_id": "b002", "user_id": "u0033", "k": 10},
    ]
    results = []
    for q in requests_batch:
        results.append({"request_id": q["request_id"], "user_id": q["user_id"], "k": q["k"],
                        "items": items_for_user(d, R, rec, S, S2, q["user_id"], q["k"], 0)})
    batch = {
        "schema": "day-03-perf-batch-response-sample/v1",
        "note": "批量查询与单条查询使用同一近邻和排序规则。",
        "request": {"method": "POST", "path": "/api/recommend/batch",
                    "body": {"requests": requests_batch}},
        "response": {"content_version": 0, "results": results},
    }
    with open(os.path.join(HERE, "batch_response_sample.json"), "w", encoding="utf-8") as f:
        json.dump(batch, f, ensure_ascii=False, indent=2)
    print("wrote single_response_sample.json / batch_response_sample.json",
          "single items", len(items), "batch results", len(results))


if __name__ == "__main__":
    main()
