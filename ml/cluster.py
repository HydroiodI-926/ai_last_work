"""K-Means 与轮廓系数, 用于用户分群与分群数选择。"""
import numpy as np


def kmeans(X, k, seed=42, iters=100, history=None):
    """标准 K-Means: 随机选点初始化 + 最近质心分配 + 质心更新。"""
    rng = np.random.default_rng(seed)
    X = np.asarray(X, dtype=np.float64)
    C = X[rng.choice(len(X), k, replace=False)].copy()
    # 不能用全零初始化: 首轮 argmin 若恰好全 0 会被 np.array_equal 误判为已收敛而直接 break（F06）
    labels = np.full(len(X), -1, dtype=int)
    for _ in range(iters):
        d = ((X[:, None, :] - C[None, :, :]) ** 2).sum(axis=2)
        new = d.argmin(axis=1)
        if np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                C[j] = X[labels == j].mean(axis=0)
        if history is not None:  # 可选: 每轮更新后的惯性，供搜索记录真实收敛曲线
            history.append({"iter": len(history) + 1,
                            "inertia": float(((X - C[labels]) ** 2).sum())})
    inertia = ((X - C[labels]) ** 2).sum()
    return labels, C, inertia


def silhouette(X, labels):
    """轮廓系数, 取值 [-1, 1], 越大表示簇内越紧、簇间越远。"""
    X = np.asarray(X, dtype=np.float64)
    n = len(X)
    if len(set(labels)) < 2:
        return 0.0
    D = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(axis=2))
    s = np.zeros(n)
    for i in range(n):
        same = labels == labels[i]
        same[i] = False
        if same.sum() == 0:
            s[i] = 0.0
            continue
        a = D[i, same].mean()
        b = min(D[i, labels == c].mean() for c in set(labels) if c != labels[i])
        s[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return float(s.mean())


def choose_k(X, ks=(2, 3, 4, 5, 6, 8), seed=42):
    """遍历候选 k, 返回 [(k, silhouette, inertia), ...]。每个 k 只拟合一次（原版同种子调用两次）。"""
    out = []
    for k in ks:
        labels, _, inertia = kmeans(X, k, seed)
        out.append((k, silhouette(X, labels), inertia))
    return out