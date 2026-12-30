"""三种推荐算法: ItemKNN 基线、矩阵分解 MF、社交正则矩阵分解 SocialMF。

评分统一约定: 输出 (n_users, n_items) 的预测分矩阵, 未交互位置为待推荐候选。
"""
import numpy as np


class Popularity:
    """最热物品基线, 用于确认评测流程本身没问题。"""

    def fit(self, R):
        self.pop_ = R.sum(axis=0)
        return self

    def score(self, R):
        return np.tile(self.pop_, (R.shape[0], 1))


class ItemKNN:
    """物品协同过滤: 用物品共现相似度把用户已交互物品的分值传播开。"""

    def __init__(self, topk=30):
        self.topk = topk

    def fit(self, R):
        # 物品相似度用余弦相似度, 避免热门物品把分数拉高
        num = R.T @ R
        norm = np.sqrt((R ** 2).sum(axis=0))
        self.S_ = num / (norm[:, None] * norm[None, :] + 1e-9)
        np.fill_diagonal(self.S_, 0.0)
        return self

    def neighbors(self, n_base=None):
        """按相似度降序，边界同分时取编号小的物品。新帖列不占用近邻名额。"""
        S = self.S_[:n_base, :n_base].copy()
        if self.topk < S.shape[0]:
            order = np.argsort(-S, axis=1, kind="stable")
            np.put_along_axis(S, order[:, self.topk:], 0.0, axis=1)
        extra = self.S_.shape[0] - S.shape[0]
        return np.pad(S, (0, extra)) if extra else S

    def score(self, R):
        return R @ self.neighbors()


def _batch_fit(model, R, W=None):
    """对照实验，固定批量优化器，只改变是否计算零位置的误差。

    目标 = 1/2 Σ C_ui (P_u·Q_i − R_ui)² + λ/2 (‖P‖² + ‖Q‖²)
           + α/2 Σ_{u<v} W_uv ‖P_u − P_v‖²。W 为对称矩阵，每条边只计一次。
    masked 时 C=1[R>0]，full 时 C=1。两项梯度都用更新前的向量。
    """
    if model.objective not in ("masked", "full"):
        raise ValueError("objective 应为 positive、masked 或 full")
    if W is not None:
        W = np.asarray(W, dtype=np.float64)
        if W.shape != (len(R), len(R)) or not np.allclose(W, W.T):
            raise ValueError("需要对称的用户关系矩阵")
        degree = W.sum(axis=1, keepdims=True)
    p, q = model.P_, model.Q_
    mask = R > 0 if model.objective == "masked" else None
    for _ in range(model.epochs):
        err = p @ q.T - R
        if mask is not None:
            err *= mask
        dp = err @ q + model.lam * p
        dq = err.T @ p + model.lam * q
        if W is not None:
            dp += model.alpha * (degree * p - W @ p)
        p -= model.lr * dp
        q -= model.lr * dq
        if not np.isfinite(p).all() or not np.isfinite(q).all():
            raise FloatingPointError("分解未收敛，请减小批量学习率")
    return model


class MF:
    """默认按全矩阵平方误差批量更新。positive 用于复算逐条正反馈的旧对照。
    沿用原顺序，先更新用户向量，再用相同残差和新用户向量更新物品向量。
    masked 与 full 为同一批量优化器下的两种重构范围，见 _batch_fit。
    """

    def __init__(self, k=16, epochs=40, lr=0.01, lam=0.05, seed=42, objective="full"):
        self.k, self.epochs, self.lr, self.lam, self.seed = k, epochs, lr, lam, seed
        self.objective = objective

    def fit(self, R):
        rng = np.random.default_rng(self.seed)
        n, m = R.shape
        self.P_ = rng.normal(0, 0.1, (n, self.k))
        self.Q_ = rng.normal(0, 0.1, (m, self.k))
        if self.objective != "positive":
            return _batch_fit(self, R)
        for _ in range(self.epochs):
            for i in range(n):
                idx = np.where(R[i] > 0)[0]
                for j in idx:
                    err = R[i, j] - self.P_[i] @ self.Q_[j]
                    self.P_[i] += self.lr * (err * self.Q_[j] - self.lam * self.P_[i])
                    self.Q_[j] += self.lr * (err * self.P_[i] - self.lam * self.Q_[j])
        return self

    def score(self, R):
        return self.P_ @ self.Q_.T


class SocialMF:
    """社交正则矩阵分解(SocialMF, 课内社交推荐算法)。

    与 MF 使用相同的重构范围。positive 每轮在每位用户的正反馈更新后
    加一次社交项，α/2 Σ_{i<j} W_ij ‖P_i − P_j‖²，按无向边计数。
    """

    def __init__(self, k=16, epochs=40, lr=0.01, lam=0.05, alpha=0.6, seed=42, objective="full"):
        self.objective = objective
        self.k, self.epochs, self.lr = k, epochs, lr
        self.lam, self.alpha, self.seed = lam, alpha, seed

    def fit(self, R, W):
        rng = np.random.default_rng(self.seed)
        n, m = R.shape
        self.P_ = rng.normal(0, 0.1, (n, self.k))
        self.Q_ = rng.normal(0, 0.1, (m, self.k))
        if self.objective != "positive":
            return _batch_fit(self, R, W)
        D = W.sum(axis=1)
        for _ in range(self.epochs):
            for i in range(n):
                idx = np.where(R[i] > 0)[0]
                for j in idx:
                    err = R[i, j] - self.P_[i] @ self.Q_[j]
                    self.P_[i] += self.lr * (err * self.Q_[j] - self.lam * self.P_[i])
                    self.Q_[j] += self.lr * (err * self.P_[i] - self.lam * self.Q_[j])
                # 社交正则: 让关系紧密的用户向量彼此靠近。
                # 无向边各计一次，社交项对 P_i 的梯度为 alpha*sum_j W_ij(P_i-P_j)。
                # 原版把 diff 加到 P_i 是梯度上升（F07），这里改为减（负梯度方向）。
                if D[i] > 0:
                    diff = (W[i][:, None] * (self.P_[i] - self.P_)).sum(axis=0)
                    self.P_[i] -= self.lr * self.alpha * diff
        return self

    def score(self, R):
        return self.P_ @ self.Q_.T


def unseen_top_k(train_row, scores, k):
    """仅排未互动列。列顺序为帖子编号升序，同分时保持该顺序。"""
    candidates = np.flatnonzero(train_row == 0)
    return candidates[np.argsort(-scores[candidates], kind="stable")[:k]]


def precision_at_k(R_train, R_test, S, k=10):
    """P@K: 在留出集上统计, 候选池排除训练集已交互物品。"""
    n = R_train.shape[0]
    hit = 0.0
    for i in range(n):
        cand = unseen_top_k(R_train[i], S[i], k)
        hit += sum(R_test[i, j] for j in cand)
    return float(hit / (n * k))


def recall_at_k(R_train, R_test, S, k=10):
    hit, total = 0.0, float(R_test.sum())
    for i in range(R_train.shape[0]):
        cand = unseen_top_k(R_train[i], S[i], k)
        hit += sum(R_test[i, j] for j in cand)
    return float(hit / total) if total else 0.0


def cold_start_users(R_train, R_test, S, k=10, min_inter=3):
    """训练集交互数少于 min_inter 的用户视为冷启动用户, 单独统计 P@K。"""
    cold = np.where((R_train > 0).sum(axis=1) < min_inter)[0]
    if len(cold) == 0:
        return 0.0, 0
    hit = 0.0
    for i in cold:
        cand = unseen_top_k(R_train[i], S[i], k)
        hit += sum(R_test[i, j] for j in cand)
    return float(hit / (len(cold) * k)), int(len(cold))