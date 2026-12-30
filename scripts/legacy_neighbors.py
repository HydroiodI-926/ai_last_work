"""历史算法的同分重放。只记录会影响选票或截断的近邻下标，不存预测或分数。"""
import numpy as np


class TieOrder:
    def __init__(self, saved=None):
        self.saved = saved
        self.orders = {}

    def select(self, key, costs, order, k, *, boundary_only=False):
        """以更小的 cost 为优。保存顺序只能在相等的距离或相似度间决胜。"""
        k = min(k, len(costs))
        local = order[:k]
        edge = k < len(costs) and costs[order[k]] == costs[order[k - 1]]
        if boundary_only:
            # 帖子只有第 k 名发生正相似度平票时，掩码才可能改变得分。
            if not edge or costs[order[k - 1]] == 0:
                return local
        elif not edge and len(np.unique(costs[local])) == k:
            return local
        recorded = local.tolist() if self.saved is None else self.saved.get(key)
        if (not isinstance(recorded, list) or len(recorded) != k
                or any(type(j) is not int or j < 0 or j >= len(costs) for j in recorded)
                or len(set(recorded)) != k
                or not np.array_equal(costs[recorded], np.sort(costs)[:k])):
            raise ValueError(f"历史近邻缺失、重复或超出同分范围 {key}")
        self.orders[key] = recorded
        return np.asarray(recorded, dtype=int)

    def finish(self):
        if self.saved is not None and self.orders != self.saved:
            raise ValueError("同分记录与本轮输入不对应")
        return self.orders
