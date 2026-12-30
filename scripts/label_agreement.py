#!/usr/bin/env python
"""按 text_id 对照两份标注，计算一致率与 Cohen's κ。

文件配对不能证明两位标注者各自独立填写。本项目实际使用的历史 A 表与
匿名初标对照见 scripts/check_annotation_pair.py，以下通用命令请在独立目录使用。
  python scripts/label_agreement.py template
  python scripts/label_agreement.py pair --a replay/annotations/initial_A.csv --b replay/annotations/initial_B.csv
  python scripts/check_annotation_pair.py --check

多分类非加权 Cohen's κ
  po = (1/n) * Σ_i 1[a_i == b_i]                    （一致率 / agreement_rate）
  pe = Σ_c P_A(c) * P_B(c)                            （随机一致期望）
  κ  = (po - pe) / (1 - pe)                           （pe == 1 时 undefined）
"""
import argparse
import csv
import json
import os
import sys

LABELS = ["normal", "ad", "abuse", "privacy"]


def _read_annot(path):
    """读一份标注文件：必须有 text_id, label 两列；text_id 不重复、label 非空。"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        cols = list(r.fieldnames or [])
        rows = list(r)
    need = {"text_id", "label"}
    if not need.issubset(set(c.strip() for c in cols)):
        raise ValueError("annotation file must have columns text_id,label; got %r" % (cols,))
    out = {}
    for i, row in enumerate(rows, 2):
        tid = (row.get("text_id") or "").strip()
        lab = (row.get("label") or "").strip()
        if not tid:
            raise ValueError("%s line %d: empty text_id" % (path, i))
        if tid in out:
            raise ValueError("%s line %d: duplicate text_id %s" % (path, i, tid))
        if not lab:
            raise ValueError("%s line %d: empty label for %s (盲标未填完)" % (path, i, tid))
        out[tid] = lab
    return out


def cohen_kappa(a, b):
    """a, b: 等长标签序列 -> (po, pe, kappa)."""
    if len(a) != len(b):
        raise ValueError("length mismatch")
    n = len(a)
    if n == 0:
        raise ValueError("empty")
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    cats = sorted(set(a) | set(b))
    pe = sum((sum(1 for x in a if x == c) / n) * (sum(1 for y in b if y == c) / n) for c in cats)
    kappa = None if abs(1.0 - pe) < 1e-15 else (po - pe) / (1.0 - pe)
    return po, pe, kappa


def pair(a_path, b_path, out_dir):
    A = _read_annot(a_path)
    B = _read_annot(b_path)
    only_a = sorted(set(A) - set(B))
    only_b = sorted(set(B) - set(A))
    common = sorted(set(A) & set(B))
    if not common:
        raise SystemExit("no common text_id between the two files")
    av = [A[t] for t in common]
    bv = [B[t] for t in common]
    po, pe, kappa = cohen_kappa(av, bv)

    cats = sorted(set(av) | set(bv))
    conf = {x: {y: 0 for y in cats} for x in cats}
    for x, y in zip(av, bv):
        conf[x][y] += 1

    out = {
        "task": "Label agreement (paired by text_id)",
        "a": os.path.abspath(a_path), "b": os.path.abspath(b_path),
        "n_a": len(A), "n_b": len(B), "n_paired": len(common),
        "n_only_a": len(only_a), "n_only_b": len(only_b),
        "only_a_sample": only_a[:20], "only_b_sample": only_b[:20],
        "agreement_count": int(round(po * len(common))),
        "agreement_rate": round(po, 6),
        "expected_agreement_pe": round(pe, 6),
        "cohen_kappa": None if kappa is None else round(kappa, 6),
        "confusion_matrix": conf,
        "labels": cats,
        "note": "多分类非加权 Cohen's kappa；n_paired 为两边 text_id 交集（仅交集参与统计）",
    }
    os.makedirs(out_dir, exist_ok=True)
    jpath = os.path.join(out_dir, "label_agreement.json")
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    mpath = os.path.join(out_dir, "label_agreement.md")
    with open(mpath, "w", encoding="utf-8") as f:
        f.write("# 按编号配对的文件一致性结果\n\n")
        f.write("- n_paired = %d, agreement_rate = %.6f, expected_pe = %.6f, cohen_kappa = %s\n"
                % (out["n_paired"], out["agreement_rate"], out["expected_agreement_pe"],
                   out["cohen_kappa"]))
        f.write("\n| A\\B | " + " | ".join(cats) + " |\n|---|---" + "|---" * len(cats) + "|\n")
        for x in cats:
            f.write("| %s | " % x + " | ".join(str(conf[x][y]) for y in cats) + " |\n")
    print(json.dumps({k: out[k] for k in ("n_paired", "agreement_rate", "cohen_kappa")},
                     ensure_ascii=False))
    return out


def make_template(ids_json, out_dir, prefix="blind_template"):
    """只写 text_id 列 + 空的 label 列（无任何标签）。"""
    with open(ids_json, encoding="utf-8-sig", newline="") as f:
        if str(ids_json).lower().endswith(".csv"):
            ids = [row["text_id"] for row in csv.DictReader(f)]
        else:
            obj = json.load(f)
            ids = obj["text_ids"] if isinstance(obj, dict) else obj
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("样本编号为空或重复")
    if any(os.path.exists(os.path.join(out_dir, "%s_%s.csv" % (prefix, who))) for who in ("A", "B")):
        raise FileExistsError("目标目录已有标注文件，请选择新目录")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for who in ("A", "B"):
        p = os.path.join(out_dir, "%s_%s.csv" % (prefix, who))
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["text_id", "label"])
            for t in ids:
                w.writerow([t, ""])
        paths.append(p)
    print("wrote %s (%d text_id rows each, label column empty)" % (", ".join(paths), len(ids)))
    return paths


def status(out_dir):
    """检查 out_dir 下是否存在两份可配对的标注文件。缺 -> blocked，退出码 2。"""
    cands = []
    for n in sorted(os.listdir(out_dir)) if os.path.isdir(out_dir) else []:
        if n.endswith(".csv") and ("annotator" in n or "annotation" in n or "blind_filled" in n):
            cands.append(n)
    rep = {"status": "blocked" if len(cands) < 2 else "ready",
           "candidate_annotation_files": cands,
           "message": ("仅发现两个或更多候选文件，未验证独立性和标注内容。" if len(cands) >= 2 else
                       "候选文件不足两份，空白模板在 reports/label_agreement/blank/。")}
    print(json.dumps(rep, ensure_ascii=False))
    return 0 if len(cands) >= 2 else 2


def main(argv=None):
    ap = argparse.ArgumentParser(description="Day 2 / 2.1 label agreement (Cohen's kappa)")
    sub = ap.add_subparsers(dest="cmd")

    p1 = sub.add_parser("template")
    p1.add_argument("--ids", default="reports/label_agreement/blind_input.csv")
    p1.add_argument("--out", default="replay/annotations")

    p2 = sub.add_parser("pair")
    p2.add_argument("--a", required=True)
    p2.add_argument("--b", required=True)
    p2.add_argument("--out", default="replay/label_comparison")

    p3 = sub.add_parser("status")
    p3.add_argument("--out", default="reports/label_agreement")

    a = ap.parse_args(argv)
    if a.cmd == "template":
        make_template(a.ids, a.out)
        return 0
    if a.cmd == "pair":
        pair(a.a, a.b, a.out)
        return 0
    if a.cmd == "status":
        return status(a.out)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
