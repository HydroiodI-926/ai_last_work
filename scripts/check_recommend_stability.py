#!/usr/bin/env python3
"""运行 python scripts/check_recommend_stability.py，复核全量 D1 新帖曝光前后的旧帖排序。"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import data as D  # noqa: E402
from legacy_neighbors import TieOrder  # noqa: E402
from recommend_service import (MAX_DYNAMIC_SLOTS, RecommendService,  # noqa: E402
                               masked_similarity, rank_candidates)


def changes(before, after):
    return {
        "order_or_set_changed_users": sum(a != b for a, b in zip(before, after)),
        "set_changed_users": sum(set(a) != set(b) for a, b in zip(before, after)),
    }


def ranking_check(R, ids):
    """对照十次划分的未舍入离线分数及服务端四位排序。交互、候选和分母相同。"""
    from train import _leave_out
    from recommend import ItemKNN

    changes_by_seed = []
    for seed in range(42, 52):
        train, test = _leave_out(R, ratio=0.2, seed=seed)
        model = ItemKNN(topk=30).fit(train)
        offline = model.score(train)
        online = train.astype(np.float64) @ masked_similarity(model).astype(np.float64)
        raw_ids, shown_ids = [], []
        hits = [0, 0]
        for i in range(len(R)):
            candidates = np.flatnonzero(train[i] == 0).tolist()
            raw_ids.append(sorted(candidates, key=lambda j: (-float(offline[i, j]), ids[j]))[:10])
            shown_ids.append(rank_candidates(online[i], train[i], ids, 10))
            for n, items in enumerate((raw_ids[-1], shown_ids[-1])):
                hits[n] += int(test[i, items].sum())
        changes_by_seed.append({"seed": seed, **changes(raw_ids, shown_ids),
                                "offline_hits": hits[0], "service_hits": hits[1]})
    return {"seeds": changes_by_seed,
            "pairs": len(R) * len(changes_by_seed),
            "order_or_set": sum(row["order_or_set_changed_users"] for row in changes_by_seed),
            "set_changed": sum(row["set_changed_users"] for row in changes_by_seed),
            "offline_hits": sum(row["offline_hits"] for row in changes_by_seed),
            "service_hits": sum(row["service_hits"] for row in changes_by_seed)}


def legacy_rankings(model, interactions, ids, limit, choices):
    """复原旧近邻的逆序截断，旧算法的前后两次都使用相同规则。"""
    sim = np.zeros_like(model.S_)
    for i, row in enumerate(model.S_[:len(ids)]):
        # 下标对应本轮列顺序。新帖只参与旧版掩码的边界选择。
        idx = choices.select(f"{len(row)}:{ids[i]}", -row, np.argsort(row)[::-1],
                             model.topk, boundary_only=True)
        sim[i, idx] = row[idx]
    scores = interactions.astype(np.float64) @ sim[:len(ids), :len(ids)].astype(np.float64)
    return [[ids[j] for j in rank_candidates(x, r, ids, limit)]
            for x, r in zip(scores, interactions)]


def compute(replay=None):
    choices = TieOrder(replay)
    data = D.load_all(ROOT / "data")
    users = [u["user_id"] for u in data["users"]]
    ids = [item["item_id"] for item in data["items"]]
    R = D.build_matrix(data["inter"], len(users), len(ids))
    svc = RecommendService(data["items"], R, topk=30)
    k = 10
    original = [svc.recommend(uid, k) for uid in users]
    mask = masked_similarity(svc.rec)
    previous = legacy_rankings(svc.rec, R, ids, k, choices)
    cutoff = np.sort(svc.rec.S_, axis=1)[:, ::-1][:, svc.topk - 1:svc.topk + 1]
    report = {
        "numpy": np.__version__, "seed": None, "users": len(users), "base_items": len(ids),
        "interactions": len(data["inter"]), "neighbors": svc.topk, "feed_size": k,
        "positive_ties_at_cutoff": [iid for iid, (a, b) in zip(ids, cutoff) if a == b and a > 0],
        "note": "全量 D1，无随机抽样。按新帖占位后可见的旧帖数量比较等长前缀。旧算法并列结果可能随 NumPy 版本或平台变化。",
        "same_candidates": ranking_check(R, ids),
        "masked_example": {
            "user": "u0066", "source": "i0005", "candidate": "i0004",
            "raw_cosine": round(float(svc.rec.S_[4, 3]), 6),
            "after_top30": float(mask[4, 3]),
            "source_interacted": bool(R[65, 4]),
        },
        "cases": [],
    }
    for count in (1, 2, 11):
        while len(svc.dynamic_items) < count:
            svc.add_item("新帖%d" % (len(svc.dynamic_items) + 1))
        slots = min(count, MAX_DYNAMIC_SLOTS)
        limit = k - slots
        expected = [[x["item_id"] for x in row[:limit]] for row in original]

        # 旧版对扩维后的整行取近邻。投稿分必高于基础候选，故可单独比较旧帖前缀。
        legacy = legacy_rankings(svc.rec, svc.R[:, :len(ids)], ids, limit, choices)

        # 现版直接走服务，除版本号外，逐条核验旧帖分数、理由及全部依据。
        newest = [x["item_id"] for x in svc.dynamic_items[-slots:][::-1]]
        current = []
        for uid, old in zip(users, original):
            result = svc.recommend(uid, k)
            if [x["item_id"] for x in result[:slots]] != newest:
                raise AssertionError(f"{count} 条投稿后 {uid} 的优先展示位异常")
            if result[slots:] != [dict(x, content_version=count) for x in old[:limit]]:
                raise AssertionError(f"{count} 条投稿后 {uid} 的旧帖或理由变化")
            current.append([x["item_id"] for x in result[slots:]])
        np.testing.assert_array_equal(svc._ensure_s2(), np.pad(mask, (0, count)))
        report["cases"].append({
            "new_posts": count, "base_slots": limit,
            "legacy": changes([r[:limit] for r in previous], legacy), "current": changes(expected, current),
        })
    report["legacy_neighbors"] = choices.finish()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="用归档的同分边界复算表 15a，并列出本机旧版结果")
    args = parser.parse_args()
    native = compute()
    if not args.check:
        print(json.dumps(native, ensure_ascii=False, indent=2))
    else:
        archive = ROOT / "reports/rec/stability.json"
        saved = json.loads(archive.read_text(encoding="utf8"))
        actual = compute(saved["legacy_neighbors"])
        print(f"NumPy 本机 {actual['numpy']}，存档 {saved['numpy']}")
        for local, replayed in zip(native["cases"], actual["cases"], strict=True):
            print(local["new_posts"], "篇，旧版本机", local["legacy"], "旧版重放", replayed["legacy"])
            if local["current"] != replayed["current"]:
                raise SystemExit("修正后的推荐不应受到旧版同分顺序影响")
        # NumPy 版本是环境说明，所有实验数值和近邻下标仍逐项核对。
        if actual | {"numpy": saved["numpy"]} != saved:
            raise SystemExit("推荐对照结果与存档不一致")
        print("OK reports/rec/stability.json")
