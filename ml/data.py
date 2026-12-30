"""数据加载与切分。所有算法只依赖 numpy，便于学生逐行读懂。"""
import csv
import os
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

import numpy as np


def _read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _upgrade_course_time(data_dir, rows, context, *, legacy_minutes=False):
    """仅迁移课程原表。旧表的时差按小时保存，抽到的数实际是分钟。"""
    if not context or "is_evening" in context[0]:
        return
    # 不能把第三方正常的长跨度时间戳也压缩为 14 天。
    original = {
        "interactions.csv": "fb8ef5148673cf38b99b1c41175ea1d11d35d34d044e17fac17fe4064dc8d0c5",
        "context.csv": "eee2f11e0178538128894830319dd27e4c487da53d31b02ea6c0eaa6d4e1fea5",
    }
    for name, expected in original.items():
        raw = (Path(data_dir) / name).read_bytes().replace(b"\r\n", b"\n")
        if not legacy_minutes and hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("旧情境表与课程快照不符，原样读取请传 raw=True，确认是旧生成器的其他种子请传 legacy_minutes=True")
    base = datetime(2026, 3, 1)
    for event, ctx in zip(rows, context, strict=True):
        if any(ctx[k] != event[k] for k in ("user_id", "item_id", "hour", "device")):
            raise ValueError("旧情境表与互动记录未逐行对齐")
        delta = datetime.fromisoformat(event["ts"]) - base
        if delta % timedelta(hours=1) or not timedelta() <= delta <= timedelta(hours=14*24*60):
            raise ValueError("旧时间偏移超出生成范围")
        tm = base + timedelta(minutes=delta // timedelta(hours=1))
        event["ts"] = str(tm)
        event["hour"] = ctx["hour"] = str(tm.hour)
        ctx["is_evening"] = str(int(tm.hour >= 18))
        ctx["is_weekend"] = str(int(tm.weekday() >= 5))


def load_all(data_dir="data", *, raw=False, legacy_minutes=False):
    """默认读取修正后的时间和情境字段。raw=True 仅用于复核原表。"""
    if raw and legacy_minutes:
        raise ValueError("原样读取与迁移旧版时间不能同时指定")
    dataset = {
        "users": _read(os.path.join(data_dir, "users.csv")),
        "items": _read(os.path.join(data_dir, "items.csv")),
        "social": _read(os.path.join(data_dir, "social.csv")),
        "inter": _read(os.path.join(data_dir, "interactions.csv")),
        "texts": _read(os.path.join(data_dir, "texts.csv")),
        "context": _read(os.path.join(data_dir, "context.csv")),
    }
    if not raw:
        _upgrade_course_time(data_dir, dataset["inter"], dataset["context"], legacy_minutes=legacy_minutes)
    return dataset


def build_matrix(inter, n_users, n_items):
    """返回 0/1 隐式反馈矩阵 R (n_users x n_items)。"""
    R = np.zeros((n_users, n_items), dtype=np.float32)
    uid = {f"u{i + 1:04d}": i for i in range(n_users)}
    iid = {f"i{j + 1:04d}": j for j in range(n_items)}
    for r in inter:
        R[uid[r["user_id"]], iid[r["item_id"]]] = 1.0
    return R


def train_test_split(rows, test_ratio=0.2, seed=42):
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(rows))
    cut = int(len(rows) * (1 - test_ratio))
    return [rows[i] for i in idx[:cut]], [rows[i] for i in idx[cut:]]


def build_text_matrix(texts, *, fit_indices=None, features="count"):
    """只用拟合行确定词表和训练类别编码，返回 X、y、特征列映射及类别顺序。

    count 统计单字次数，binary 只记出现与否，bigram 同时统计单字和相邻双字。
    只传入训练集时可省略 fit_indices。转换其他行时跳过未见特征。
    """
    if features not in ("count", "binary", "bigram"):
        raise ValueError("未知文本特征")
    fit = texts if fit_indices is None else [texts[i] for i in fit_indices]
    if not fit:
        raise ValueError("拟合集不能为空")

    def terms(text):
        yield from text
        if features == "bigram":
            for i in range(len(text) - 1):
                yield text[i:i+2]

    tokens = {term for row in fit for term in terms(row["text"])}
    vocab = {term: i for i, term in enumerate(sorted(tokens))}
    labels = sorted({row["label"] for row in fit})
    X = np.zeros((len(texts), len(vocab)), dtype=np.float32)
    for i, row in enumerate(texts):
        for term in terms(row["text"]):
            if term in vocab:
                X[i, vocab[term]] += 1
    if features == "binary":
        np.minimum(X, 1, out=X)
    # 只出现在留出集的类别追加到末尾，不能改变训练样本的编码。
    labels.extend(sorted({row["label"] for row in texts}.difference(labels)))
    y = np.array([labels.index(row["label"]) for row in texts])
    return X, y, vocab, labels


def social_edges(social, n_users):
    uid = {f"u{i + 1:04d}": i for i in range(n_users)}
    return [(uid[e["src"]], uid[e["dst"]], float(e["weight"])) for e in social]


def jaccard_matrix(R):
    """由交互矩阵估计用户相似度(社交关系的补充信号)。"""
    inter = R > 0
    n = R.shape[0]
    S = np.zeros((n, n), dtype=np.float32)
    for i in range(n):
        for j in range(i + 1, n):
            u, v = inter[i], inter[j]
            denom = u.sum() + v.sum() - (u & v).sum()
            S[i, j] = S[j, i] = (u & v).sum() / denom if denom else 0.0
    return S


def group_users_by_dept(users):
    g = defaultdict(list)
    for u in users:
        g[u["dept"]].append(u["user_id"])
    return dict(g)