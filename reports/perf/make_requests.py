# -*- coding: utf-8 -*-
"""生成 Day 3 / 3.5 的固定推荐请求集 reports/perf/requests.json（确定性，无随机数）。

用法（cwd = ai_last_work-B）:
    python reports/perf/make_requests.py
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "requests.json")


def main():
    with open(os.path.join(ROOT, "data", "users.csv"), encoding="utf-8") as f:
        users = [r["user_id"] for r in csv.DictReader(f)]
    su = sorted(users)
    measure_users = su[::8]          # 40
    warmup_users = su[1::32]         # 10
    assert len(measure_users) == 40 and len(warmup_users) == 10
    assert not (set(measure_users) & set(warmup_users))

    warmup_requests = []
    for i, u in enumerate(warmup_users):
        for rep in (1, 2):
            warmup_requests.append({
                "request_id": "w%03d" % (len(warmup_requests) + 1),
                "user_id": u, "k": 10, "rep": rep,
            })
    assert len(warmup_requests) == 20

    requests = []
    for block in range(6):
        for idx, u in enumerate(measure_users):
            requests.append({
                "request_id": "m%04d" % (len(requests) + 1),
                "block": block,
                "block_name": "cold" if block == 0 else "hot",
                "seq": len(requests) + 1,
                "user_id": u, "k": 10,
            })
    assert len(requests) == 240

    out = {
        "schema": "day-03-perf-requests/v1",
        "task": "3.5",
        "date": "2026-12-18",
        "purpose": "Day 4 推荐性能对照的固定请求集（K=10）；本轮只准备输入，不跑计时。",
        "endpoint": {"method": "GET", "path": "/api/recommend",
                     "query": {"user_id": "{user_id}", "k": 10}},
        "k": 10,
        "seed": "不适用（确定性步长，不用随机数）",
        "user_selection": {
            "source": "ai_last_work-B/data/users.csv",
            "population_n": len(users),
            "measure_method": "sorted(user_id)[::8] -> 40 个（users.csv 行序每 8 行取1）",
            "warmup_method": "sorted(user_id)[1::32] -> 10 个（与 measure 用户不重叠）",
            "note": "不是按交互数/性能挑选；名单固定，不可用结果回改。",
        },
        "measure_users": measure_users,
        "warmup_users": warmup_users,
        "concurrency_levels": [1, 4, 8],
        "warmup_requests_per_level": 20,
        "n_effective_per_level": 240,
        "request_count": 240,
        "unique_keys": 40,
        "has_duplicate_requests": True,
        "duplicate_note": "block 0 的 40 个 (user_id,k=10) 在 block 1..5 原样重复，用来测缓存命中；无重复的唯一键 40 个。",
        "blocks": [
            {"block": 0, "block_name": "cold", "n": 40,
             "expected_cache_if_enabled": "miss（该档首次出现该 key）"},
            {"block": 1, "block_name": "hot", "n": 40, "expected_cache_if_enabled": "hit"},
            {"block": 2, "block_name": "hot", "n": 40, "expected_cache_if_enabled": "hit"},
            {"block": 3, "block_name": "hot", "n": 40, "expected_cache_if_enabled": "hit"},
            {"block": 4, "block_name": "hot", "n": 40, "expected_cache_if_enabled": "hit"},
            {"block": 5, "block_name": "hot", "n": 40, "expected_cache_if_enabled": "hit"},
        ],
        "warmup_requests": warmup_requests,
        "requests": requests,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("wrote", OUT, "requests", len(requests), "warmup", len(warmup_requests))


if __name__ == "__main__":
    main()
