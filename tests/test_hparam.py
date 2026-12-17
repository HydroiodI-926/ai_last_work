"""Day 2 / 2.2-2.3 回归测试：F05 梯度尺度、F06 首轮提前退出，以及搜索产物结构。

运行（cwd = ai_last_work-A 根）：
    python -m unittest discover -s tests -p "test_hparam.py" -v
"""
import csv
import json
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ML_DIR = os.path.join(ROOT, "ml")
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

import cluster as C  # noqa: E402
import supervised as SV  # noqa: E402

HP_ROOT = os.path.join(ROOT, "reports", "hparam")


def _softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _manual_first_step_w(X, y, lr):
    """全批量梯度下降第一步的**均值**梯度：-lr * X^T (P0 - Y) / n。"""
    n = X.shape[0]
    k = int(y.max()) + 1
    Y = np.zeros((n, k))
    Y[np.arange(n), y] = 1.0
    P = np.full((n, k), 1.0 / k)
    err = P - Y
    return -lr * (X.T @ err) / n


class F05GradientScaleTest(unittest.TestCase):
    """F05 回归：权重梯度原为样本和、偏置用均值（差 n 倍）。"""

    def test_f05_first_step_matches_mean_gradient_not_sum(self):
        # 四样本一维算例（docs/baseline-audit.md F05 的原版输出）
        X = np.array([[0.0], [1.0], [2.0], [3.0]])
        y = np.array([1, 1, 0, 0])
        m = SV.LogisticRegression(lr=0.05, epochs=1, l2=0.0).fit(X, y)
        np.testing.assert_allclose(m.w_, np.array([[0.025, -0.025]]), rtol=0, atol=1e-12)
        # 原版（bug）是样本和梯度：4 倍，等于 [0.1, -0.1]
        np.testing.assert_allclose(
            _manual_first_step_w(X, y, 0.05) * 4, np.array([[0.1, -0.1]]), rtol=0, atol=1e-12)
        self.assertNotAlmostEqual(float(m.w_[0, 0]), 0.1)

    def test_f05_weight_step_equals_manual_mean_gradient(self):
        X = np.array([[0.0], [1.0], [2.0], [3.0]])
        y = np.array([1, 1, 0, 0])
        m = SV.LogisticRegression(lr=0.05, epochs=1, l2=0.0).fit(X, y)
        np.testing.assert_allclose(m.w_, _manual_first_step_w(X, y, 0.05), rtol=0, atol=1e-12)

    def test_f05_weight_and_bias_same_scale(self):
        # 非对称标签，使 err.mean(axis=0) 非零：偏置本就用均值，权重要对齐同一尺度
        X = np.array([[1.0], [2.0], [3.0], [4.0]])
        y = np.array([0, 0, 0, 1])
        lr = 0.3
        m = SV.LogisticRegression(lr=lr, epochs=1, l2=0.0).fit(X, y)
        n = len(y)
        k = int(y.max()) + 1
        Y = np.zeros((n, k))
        Y[np.arange(n), y] = 1.0
        err = np.full((n, k), 1.0 / k) - Y
        np.testing.assert_allclose(m.b_, -lr * err.mean(axis=0), rtol=0, atol=1e-12)
        np.testing.assert_allclose(m.w_, -lr * (X.T @ err) / n, rtol=0, atol=1e-12)

    def test_f05_loss_history_is_per_epoch(self):
        X = np.array([[0.0], [1.0], [2.0], [3.0]])
        y = np.array([1, 1, 0, 0])
        m = SV.LogisticRegression(lr=0.05, epochs=20, l2=0.0).fit(X, y)
        self.assertEqual(len(m.loss_history_), 20)
        self.assertGreater(m.loss_history_[0], m.loss_history_[-1])


class F06FirstIterationTest(unittest.TestCase):
    """F06 回归：labels 初始全零导致首轮 new==labels 提前 break。"""

    def test_f06_kmeans_k1_first_iteration_updates_centroid_to_mean(self):
        X = np.array([[0.0], [3.0], [6.0]])
        labels, centroids, inertia = C.kmeans(X, 1, seed=42)
        self.assertEqual(labels.tolist(), [0, 0, 0])
        self.assertAlmostEqual(float(centroids[0, 0]), 3.0, places=12)
        self.assertAlmostEqual(float(inertia), 18.0, places=12)

    def test_f06_kmeans_history_records_actual_iterations(self):
        X = np.array([[0.0], [3.0], [6.0]])
        hist = []
        labels, centroids, inertia = C.kmeans(X, 1, seed=42, history=hist)
        self.assertGreaterEqual(len(hist), 1)
        self.assertEqual(hist[-1]["inertia"], float(inertia))
        self.assertAlmostEqual(hist[-1]["inertia"], 18.0, places=12)

    def test_f06_choose_k_fits_each_k_once(self):
        from unittest import mock

        X = np.array([[0.0], [1.0], [3.0], [7.0], [8.0], [9.0], [20.0], [21.0], [22.0]])
        with mock.patch.object(C, "kmeans", wraps=C.kmeans) as spy:
            res = C.choose_k(X, ks=(2, 3), seed=42)
        self.assertEqual(spy.call_count, 2)  # 每个 k 只拟合一次（原版 2 次）
        self.assertEqual(len(res), 2)
        for k, sil, ine in res:
            labels, _, inertia = C.kmeans(X, k, seed=42)
            self.assertAlmostEqual(sil, C.silhouette(X, labels), places=12)
            self.assertAlmostEqual(ine, inertia, places=12)


class SearchArtifactsTest(unittest.TestCase):
    """2.2-2.3 产物结构与协议检查（依赖 reports/hparam 下已生成的日志）。"""

    @classmethod
    def setUpClass(cls):
        cls.config_path = os.path.join(ROOT, "configs", "hparam.json")
        with open(cls.config_path, encoding="utf-8") as f:
            cls.cfg = json.load(f)
        with open(os.path.join(HP_ROOT, "lr", "search_log.csv"), encoding="utf-8", newline="") as f:
            cls.lr_rows = list(csv.DictReader(f))
            cls.lr_cols = list(cls.lr_rows[0].keys()) if cls.lr_rows else []
        with open(os.path.join(HP_ROOT, "kmeans", "search_log.csv"), encoding="utf-8", newline="") as f:
            cls.km_rows = list(csv.DictReader(f))
            cls.km_cols = list(cls.km_rows[0].keys()) if cls.km_rows else []

    def test_config_has_seeds_and_grids(self):
        self.assertEqual(self.cfg["seeds"]["classification_split"], 7)
        self.assertEqual(self.cfg["lr"]["split_seed"], 7)
        self.assertEqual(self.cfg["lr"]["test_ratio"], 0.25)
        self.assertTrue(self.cfg["lr"]["grid"]["l2"])
        self.assertTrue(self.cfg["lr"]["grid"]["lr"])
        self.assertTrue(self.cfg["kmeans"]["ks"])
        self.assertGreaterEqual(len(self.cfg["kmeans"]["seeds"]), 2)

    def test_lr_log_covers_full_grid(self):
        l2s = self.cfg["lr"]["grid"]["l2"]
        lrs = self.cfg["lr"]["grid"]["lr"]
        self.assertEqual(len(self.lr_rows), len(l2s) * len(lrs))
        got = {(float(r["l2"]), float(r["lr"])) for r in self.lr_rows}
        want = {(float(a), float(b)) for a in l2s for b in lrs}
        self.assertEqual(got, want)
        self.assertTrue(all(r["status"] == "ok" for r in self.lr_rows))

    def test_lr_log_has_required_columns(self):
        for c in ["combo_id", "l2", "lr", "epochs", "seed_split", "seed_validation",
                  "status", "train_loss", "val_loss", "val_macro_f1",
                  "train_macro_f1", "sec", "curve_file"]:
            self.assertIn(c, self.lr_cols)
        for r in self.lr_rows:
            self.assertTrue(0.0 <= float(r["val_macro_f1"]) <= 1.0)

    def test_lr_curve_file_each_combo(self):
        for r in self.lr_rows:
            p = os.path.join(HP_ROOT, r["curve_file"])
            self.assertTrue(os.path.exists(p), p)
            with open(p, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), int(r["epochs"]))
            self.assertEqual(rows[0]["epoch"], "1")
            self.assertIn("train_loss", rows[0])
            # 曲线最后一个值就是日志里的 train_loss（同一轮迭代）
            self.assertAlmostEqual(float(rows[-1]["train_loss"]), float(r["train_loss"]), places=4)

    def test_kmeans_log_covers_all_k_and_seeds(self):
        ks = [int(x) for x in self.cfg["kmeans"]["ks"]]
        seeds = [int(x) for x in self.cfg["kmeans"]["seeds"]]
        self.assertEqual(len(self.km_rows), len(ks) * len(seeds))
        got = {(int(r["k"]), int(r["seed"])) for r in self.km_rows}
        self.assertEqual(got, {(k, s) for k in ks for s in seeds})
        for c in ["combo_id", "k", "seed", "iters", "status", "n_iter",
                  "silhouette", "inertia", "sec", "curve_file"]:
            self.assertIn(c, self.km_cols)

    def test_kmeans_curves_exist_and_match_n_iter(self):
        for r in self.km_rows:
            p = os.path.join(HP_ROOT, r["curve_file"])
            self.assertTrue(os.path.exists(p), p)
            with open(p, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), int(r["n_iter"]))
            self.assertAlmostEqual(float(rows[-1]["inertia"]), float(r["inertia"]), places=4)

    def test_selection_uses_sealed_test_once(self):
        p = os.path.join(HP_ROOT, "lr", "selection.json")
        self.assertTrue(os.path.exists(p))
        with open(p, encoding="utf-8") as f:
            sel = json.load(f)
        self.assertEqual(sel["sealed_test"]["evaluated_times"], 1)
        self.assertIn("selected_combo", sel)


class LabelAgreementMethodTest(unittest.TestCase):
    """2.1：label_agreement.py 的 κ 公式与盲标模板。

    注意：仓库里的 `blind_template_A/B.csv` 已由人工填入标签（不再是空白），
    空白原版另存于 `reports/label_agreement/blank/`。因此本类：
      * 空白断言只针对 `blank/` 下的存档（内容不随人工填写变化）；
      * `status()` 用临时目录自建输入，不依赖 `reports/label_agreement/` 的当前状态。
    """

    LABELS = {"normal", "ad", "abuse", "privacy"}
    BLANK_DIR = os.path.join(ROOT, "reports", "label_agreement", "blank")
    LIVE_DIR = os.path.join(ROOT, "reports", "label_agreement")

    @classmethod
    def setUpClass(cls):
        import importlib.util
        p = os.path.join(ROOT, "scripts", "label_agreement.py")
        spec = importlib.util.spec_from_file_location("label_agreement", p)
        cls.la = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.la)

    def _read(self, path):
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def test_cohen_kappa_known_small_example(self):
        po, pe, kappa = self.la.cohen_kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"])
        self.assertAlmostEqual(po, 0.75, places=12)
        self.assertAlmostEqual(pe, 0.5, places=12)
        self.assertAlmostEqual(kappa, 0.5, places=12)

    def test_template_files_shape_and_labels(self):
        """空白存档（blank/）必须仍是 200 行、两列、label 全空；
        人工填写后的模板（若存在）必须仍是 200 行、两列、label ∈ 四类之一。"""
        # ① 空白存档：内容不随人工填写变化，断言"全空"
        for who in ("A", "B"):
            p = os.path.join(self.BLANK_DIR, "blind_template_%s.csv" % who)
            self.assertTrue(os.path.exists(p), p)
            rows = self._read(p)
            self.assertEqual(len(rows), 200)
            self.assertEqual(list(rows[0].keys()), ["text_id", "label"])
            self.assertTrue(all((r.get("label") or "").strip() == "" for r in rows))

        # ② 人工填写后的模板：存在则必须结构完整、标签合法（不要求为空）
        for who in ("A", "B"):
            p = os.path.join(self.LIVE_DIR, "blind_template_%s.csv" % who)
            if not os.path.exists(p):
                continue
            rows = self._read(p)
            self.assertEqual(len(rows), 200)
            self.assertEqual(list(rows[0].keys()), ["text_id", "label"])
            for r in rows:
                self.assertIn((r.get("label") or "").strip(), self.LABELS,
                              "%s: bad label %r for %s" % (p, r.get("label"), r.get("text_id")))
            self.assertEqual(len({r["text_id"] for r in rows}), 200)

    def test_status_blocked_then_ready_in_temp_dir(self):
        """status() 的返回码用临时目录验证，不依赖仓库当前是否已有标注。"""
        import tempfile

        tmp = tempfile.mkdtemp(prefix="la_status_")
        try:
            self.assertEqual(self.la.status(tmp), 2)  # 空目录 -> blocked

            for name in ("annotator_X.csv", "annotator_Y.csv"):
                with open(os.path.join(tmp, name), "w", encoding="utf-8", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["text_id", "label"])
                    w.writerow(["t0773", "normal"])
            self.assertEqual(self.la.status(tmp), 0)  # 两份 -> ready
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
