#!/usr/bin/env python
"""Day 2 / 2.2-2.3 — LR 超参数搜索入口（可独立执行）.

用法（cwd = ai_last_work-A 根）:
    python scripts/search_lr.py --data data --config configs/hparam.json --out reports/hparam

协议（冻结，docs/schema.md §3.1）:
  * 分类划分: ml/data.py:train_test_split(list(range(900)), 0.25, seed=7)
      -> 675 train pool / 225 封存测试集（test 只在选参后评估一次）
  * 训练池再切验证集: train_test_split(list(range(675)), 0.2, seed=20261217)
      -> 540 fit / 135 val（验证集只用于选参）
  * 搜索空间: configs/hparam.json 的 lr.grid（l2 x lr 全网格），epochs 固定 lr.epochs = 400
  * 选参: max val_macro_f1；并列时 min val_loss；再并列取 combo_id 升序
  * 封存测试集: 选参结束后，用选中的 1 个组合在 675 train pool 重拟合，对 225 条测试集评估
      恰好 1 次（selection.json: sealed_test.evaluated_times = 1）

输出（--out = reports/hparam）:
  <out>/lr/search_log.csv         每个组合一行（组合/种子/状态/指标/耗时/曲线引用）
  <out>/lr/selection.json         选参结果 + 封存测试集唯一一次评估
  <out>/lr/split.json             实际使用的划分索引（可复算）
  <out>/curves/lr/<combo_id>.csv  每 epoch 的 train_loss / val_loss / val_macro_f1（实际迭代）
  <out>/curves/index_lr.json      曲线清单
"""
import argparse
import csv
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (os.path.join(ROOT, "ml"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data as D  # noqa: E402
import supervised as SV  # noqa: E402

LR_FIELDS = ["combo_id", "l2", "lr", "epochs", "seed", "n_fit", "n_val", "seed_split", "seed_validation",
             "status", "train_loss", "val_loss", "train_macro_f1", "val_macro_f1",
             "train_accuracy", "val_accuracy", "sec", "curve_file"]
CURVE_FIELDS = ["epoch", "train_loss", "val_loss", "val_macro_f1", "val_accuracy"]


def _metrics(y_true, y_pred):
    """与 ml/train.py:metrics() 同口径: accuracy + 按 set(y_true) 的 macro-F1。"""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    acc = float((y_true == y_pred).mean())
    f1s = []
    for c in set(y_true.tolist()):
        tp = int(((y_true == c) & (y_pred == c)).sum())
        fp = int(((y_true != c) & (y_pred == c)).sum())
        fn = int(((y_true == c) & (y_pred != c)).sum())
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return acc, float(np.mean(f1s))


def _round6(x):
    return float(round(float(x), 6))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Day 2 LR hyperparameter search (l2 x lr)")
    ap.add_argument("--data", default="data", help="data dir (relative to cwd)")
    ap.add_argument("--config", default="configs/hparam.json")
    ap.add_argument("--out", default="reports/hparam", help="report root")
    args = ap.parse_args(argv)

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    lc = cfg["lr"]
    l2s = [float(x) for x in lc["grid"]["l2"]]
    lrs = [float(x) for x in lc["grid"]["lr"]]
    epochs = int(lc["epochs"])
    split_seed = int(lc["split_seed"])
    val_seed = int(lc["validation_seed"])

    d = D.load_all(args.data)
    texts = d["texts"]
    # 冻结分类划分：900 -> 675 train pool / 225 sealed test（只用一次）
    tr_pool, te_idx = D.train_test_split(list(range(len(texts))), lc["test_ratio"], seed=split_seed)
    # 训练池内再切验证：675 -> 540 fit / 135 val
    sub_fit, sub_val = D.train_test_split(list(range(len(tr_pool))), lc["validation_ratio"],
                                           seed=val_seed)
    fit_idx = [tr_pool[i] for i in sub_fit]
    val_idx = [tr_pool[i] for i in sub_val]

    out = args.out
    os.makedirs(os.path.join(out, "lr"), exist_ok=True)
    os.makedirs(os.path.join(out, "curves", "lr"), exist_ok=True)

    X, y, vocab, labels = D.build_text_matrix(texts, fit_indices=fit_idx)
    X = X.astype(np.float64)
    Xf, yf = X[fit_idx], y[fit_idx]
    Xv, yv = X[val_idx], y[val_idx]

    rows = []
    curve_index = []
    for i, (l2, lr) in enumerate([(a, b) for a in l2s for b in lrs]):
        cid = "lr%02d" % i
        curve_rel = "curves/lr/%s.csv" % cid
        curve = []
        t0 = time.perf_counter()
        try:
            model = SV.LogisticRegression(lr=lr, epochs=epochs, l2=l2)

            def _cb(ep, m, _curve=curve):
                va, vf = _metrics(yv, m.predict(Xv))
                _curve.append({
                    "epoch": ep + 1,
                    "train_loss": _round6(m.loss(Xf, yf)),
                    "val_loss": _round6(m.loss(Xv, yv)),
                    "val_macro_f1": _round6(vf),
                    "val_accuracy": _round6(va),
                })

            model.fit(Xf, yf, epoch_callback=_cb)
            sec = time.perf_counter() - t0
            tra, trf = _metrics(yf, model.predict(Xf))
            vaa, vaf = _metrics(yv, model.predict(Xv))
            row = {
                "combo_id": cid, "l2": l2, "lr": lr, "epochs": epochs,
                "seed": split_seed, "n_fit": len(fit_idx), "n_val": len(val_idx),
                "seed_split": split_seed, "seed_validation": val_seed,
                "status": "ok",
                "train_loss": _round6(model.loss(Xf, yf)),
                "val_loss": _round6(model.loss(Xv, yv)),
                "train_macro_f1": _round6(trf), "val_macro_f1": _round6(vaf),
                "train_accuracy": _round6(tra), "val_accuracy": _round6(vaa),
                "sec": round(sec, 4), "curve_file": curve_rel,
            }
            with open(os.path.join(out, curve_rel), "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=CURVE_FIELDS)
                w.writeheader()
                w.writerows(curve)
            curve_index.append({"combo_id": cid, "path": curve_rel, "n_rows": len(curve)})
        except Exception as e:  # 搜索不中断: 失败组合记状态, 不参与选参
            sec = time.perf_counter() - t0
            row = {k: "" for k in LR_FIELDS}
            row.update({"combo_id": cid, "l2": l2, "lr": lr, "epochs": epochs,
                        "seed": split_seed, "n_fit": len(fit_idx), "n_val": len(val_idx),
                        "seed_split": split_seed, "seed_validation": val_seed,
                        "status": "failed", "sec": round(sec, 4), "curve_file": ""})
            row["error"] = repr(e)
            print("FAILED", cid, repr(e))
        rows.append(row)

    # ---- 选参（只看 val，不看 test） ----
    ok = [r for r in rows if r["status"] == "ok"]
    if not ok:
        raise SystemExit("no successful LR combo")
    best = min(ok, key=lambda r: (-float(r["val_macro_f1"]), float(r["val_loss"]), r["combo_id"]))

    # ---- 封存测试集：选参完成后评估恰好 1 次 ----
    final = SV.LogisticRegression(lr=float(best["lr"]), epochs=epochs, l2=float(best["l2"]))
    X, y, vocab, labels = D.build_text_matrix(texts, fit_indices=tr_pool)
    X = X.astype(np.float64)
    final.fit(X[tr_pool], y[tr_pool])          # 用 675 train pool 重拟合（选参已结束）
    te_acc, te_f1 = _metrics(y[te_idx], final.predict(X[te_idx]))
    te_loss = float(final.loss(X[te_idx], y[te_idx]))
    test_evaluated_times = 1

    # ---- 写 search_log.csv ----
    with open(os.path.join(out, "lr", "search_log.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LR_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in LR_FIELDS})

    # ---- 写 split.json ----
    split = {
        "note": "actual index arrays used by scripts/search_lr.py (0-based over texts.csv rows)",
        "texts_n": len(y), "n_features": int(X.shape[1]), "label_order": list(labels),
        "split_seed": split_seed, "test_ratio": lc["test_ratio"],
        "validation_seed": val_seed, "validation_ratio": lc["validation_ratio"],
        "n_train_pool": len(tr_pool), "n_test_sealed": len(te_idx),
        "n_fit": len(fit_idx), "n_val": len(val_idx),
        "train_pool_idx": [int(i) for i in tr_pool],
        "test_idx": [int(i) for i in te_idx],
        "fit_idx": [int(i) for i in fit_idx],
        "val_idx": [int(i) for i in val_idx],
    }
    with open(os.path.join(out, "lr", "split.json"), "w", encoding="utf-8") as f:
        json.dump(split, f, ensure_ascii=False, indent=1)

    # ---- 写 selection.json ----
    sel = {
        "task": "Day 2 / 2.2 LR selection",
        "criterion": "max val_macro_f1; tie: min val_loss; tie: combo_id asc",
        "candidate_count": len(ok),
        "selected_combo": best["combo_id"],
        "selected_params": {"l2": float(best["l2"]), "lr": float(best["lr"]), "epochs": epochs},
        "selected_metrics": {
            "train": {"loss": best["train_loss"], "macro_f1": best["train_macro_f1"],
                      "accuracy": best["train_accuracy"]},
            "val": {"loss": best["val_loss"], "macro_f1": best["val_macro_f1"],
                    "accuracy": best["val_accuracy"]},
        },
        "sealed_test": {
            "evaluated_times": test_evaluated_times,
            "n": len(te_idx),
            "fit_on": "675 train pool (refit after selection)",
            "loss": _round6(te_loss), "accuracy": _round6(te_acc), "macro_f1": _round6(te_f1),
        },
        "protocol": "selection used only val; the 225-row sealed test was evaluated exactly once, after selection",
    }
    with open(os.path.join(out, "lr", "selection.json"), "w", encoding="utf-8") as f:
        json.dump(sel, f, ensure_ascii=False, indent=2)

    with open(os.path.join(out, "curves", "index_lr.json"), "w", encoding="utf-8") as f:
        json.dump({"kind": "lr", "curves": curve_index}, f, ensure_ascii=False)

    print("search_lr: %d combos, %d ok, selected %s (l2=%g lr=%g), val_macro_f1=%.6f, test_macro_f1=%.6f"
          % (len(rows), len(ok), best["combo_id"], float(best["l2"]), float(best["lr"]),
             float(best["val_macro_f1"]), te_f1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
