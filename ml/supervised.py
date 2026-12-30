"""课内四大有监督算法的极简实现(仅 numpy)。

约定: 输入 X (n_samples, n_features), y (n_samples,) 为整数标签。
所有模型都提供 fit / predict, 便于统一网格搜索。
"""
import numpy as np


def _softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _onehot(y, n_cls):
    Y = np.zeros((len(y), n_cls))
    Y[np.arange(len(y)), y] = 1.0
    return Y


class LogisticRegression:
    """多分类逻辑回归(softmax)。

    损失 = 交叉熵 + 0.5 * l2 * ||w||^2, 用全批量梯度下降优化。
    """

    def __init__(self, lr=0.5, epochs=400, l2=0.01):
        self.lr, self.epochs, self.l2 = lr, epochs, l2

    def loss(self, X, y):
        """目标函数值: 平均交叉熵 + 0.5 * l2 * ||w||^2。"""
        P = self.predict_proba(X)
        y = np.asarray(y)
        seen = (0 <= y) & (y < self.n_cls_)
        prob = np.zeros(len(y))
        prob[seen] = P[np.flatnonzero(seen), y[seen]]
        ce = -float(np.log(prob + 1e-12).mean())
        return ce + 0.5 * self.l2 * float((self.w_ ** 2).sum())

    def fit(self, X, y, epoch_callback=None):
        self.n_cls_ = int(y.max()) + 1
        n, d = X.shape
        self.w_ = np.zeros((d, self.n_cls_))
        self.b_ = np.zeros(self.n_cls_)
        Y = _onehot(y, self.n_cls_)
        self.loss_history_ = []
        for epoch in range(self.epochs):
            P = _softmax(X @ self.w_ + self.b_)
            err = P - Y
            self.loss_history_.append(float(
                -(Y * np.log(P + 1e-12)).sum() / n + 0.5 * self.l2 * float((self.w_ ** 2).sum())))
            # 权重与偏置同尺度：都用样本均值梯度 (X.T @ err) / n。
            # 原版权重用样本和，步长被放大 n 倍（F05，见 docs/baseline-audit.md）。
            self.w_ -= self.lr * (X.T @ err / n + self.l2 * self.w_)
            self.b_ -= self.lr * err.mean(axis=0)
            if epoch_callback is not None:
                epoch_callback(epoch, self)
        return self

    def predict(self, X):
        return (X @ self.w_ + self.b_).argmax(axis=1)

    def predict_proba(self, X):
        return _softmax(X @ self.w_ + self.b_)


class KNN:
    """欧氏距离加权投票。第 k 位同距者全部入选，票重相等时选类别编号最小者。"""

    def __init__(self, k=5):
        if k < 1:
            raise ValueError("k 应为正整数")
        self.k = k

    def fit(self, X, y):
        if len(X) == 0 or len(X) != len(y):
            raise ValueError("近邻训练样本与标签数量不符或为空")
        self.X_, self.y_ = np.asarray(X, dtype=np.float64), np.asarray(y)
        return self

    def predict(self, X):
        out = []
        for row in X:
            d = np.sqrt(((self.X_ - row) ** 2).sum(axis=1))
            k = min(self.k, len(d))
            cutoff = np.partition(d, k - 1)[k - 1]
            # 固定求和次序，避免相同训练样本换序后平票结果漂移。
            idx = np.flatnonzero(d <= cutoff)
            idx = idx[np.lexsort((self.y_[idx], d[idx]))]
            votes = np.bincount(self.y_[idx], weights=1.0 / (d[idx] + 1e-6))
            out.append(votes.argmax())
        return np.array(out)


class GaussianNB:
    """高斯朴素贝叶斯, 各类特征独立假设下取对数后验最大者。"""

    def fit(self, X, y):
        self.cls_ = np.unique(y)
        self.theta_, self.var_, self.prior_ = [], [], []
        for c in self.cls_:
            Xc = X[y == c]
            self.theta_.append(Xc.mean(axis=0))
            self.var_.append(Xc.var(axis=0) + 1e-9)
            self.prior_.append(len(Xc) / len(y))
        self.theta_ = np.array(self.theta_)
        self.var_ = np.array(self.var_)
        self.prior_ = np.array(self.prior_)
        return self

    def predict(self, X):
        logp = []
        for k in range(len(self.cls_)):
            t, v = self.theta_[k], self.var_[k]
            ll = -0.5 * (((X - t) ** 2) / v + np.log(v)).sum(axis=1)
            logp.append(ll + np.log(self.prior_[k]))
        return self.cls_[np.argmax(np.array(logp), axis=0)]


class DecisionTree:
    """CART 分类树, 基尼指数选择分裂点, 支持 max_depth 剪枝。"""

    def __init__(self, max_depth=6):
        self.max_depth = max_depth

    def _gini(self, y):
        if len(y) == 0:
            return 0.0
        p = np.bincount(y) / len(y)
        return 1.0 - (p ** 2).sum()

    def _best_split(self, X, y):
        n, d = X.shape
        best = (None, None, 1e9)
        base = self._gini(y)
        for f in range(d):
            vals = np.unique(X[:, f])
            for v in vals:
                left = X[:, f] <= v
                if left.sum() < 2 or (~left).sum() < 2:
                    continue
                g = (left.sum() * self._gini(y[left])
                     + (~left).sum() * self._gini(y[~left])) / n
                if g < best[2]:
                    best = (f, v, g)
        return best

    def _build(self, X, y, depth):
        node = {"pred": int(np.bincount(y).argmax())}
        if depth >= self.max_depth or len(y) < 4:
            return node
        f, v, g = self._best_split(X, y)
        if f is None or g >= self._gini(y) - 1e-12:
            return node
        left = X[:, f] <= v
        node.update({"f": f, "v": v,
                     "left": self._build(X[left], y[left], depth + 1),
                     "right": self._build(X[~left], y[~left], depth + 1)})
        return node

    def fit(self, X, y):
        self.root_ = self._build(np.asarray(X), np.asarray(y), 0)
        return self

    def _one(self, x, node):
        while "f" in node:
            node = node["left"] if x[node["f"]] <= node["v"] else node["right"]
        return node["pred"]

    def predict(self, X):
        return np.array([self._one(x, self.root_) for x in X])


MODELS = {
    "logreg": LogisticRegression,
    "knn": KNN,
    "nb": GaussianNB,
    "tree": DecisionTree,
}