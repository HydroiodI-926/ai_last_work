"""只读核对初始 Git 快照，在临时目录重新生成六张表。无需 Git 或第三方库。"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "reports/hparam/course_inputs.json"
COMMIT = "33cd7edff40cfb61d66ecbe10ae818b473696653"
SEED = 20260101
GENERATOR = "scripts/gen_data.py"

# 从上述提交的 Git 对象逐一提取，只统一 CRLF 到 LF。不能用当前文件刷新基准。
EXPECTED = {
    GENERATOR: "3f6a8e1a0fee9ba8ef477c9dd8aaa868364f9362424a8b8f7029c89910aa10c8",
    "docs/实验任务书.md": "2910af0982e8c686347caf27bacca1bb61768f22824018b622c1c67fc580efcc",
    "data/users.csv": "4fcd10eefb8dc15cacf7d5476e025627ce8bd39a486a8f38d826248d6c01dd85",
    "data/items.csv": "9621ed782d01e1c6b9997c147de29192dcfafb28aabd145d891bca7c558723c2",
    "data/interactions.csv": "fb8ef5148673cf38b99b1c41175ea1d11d35d34d044e17fac17fe4064dc8d0c5",
    "data/texts.csv": "e12c3388f1b6e631ca9479a31b616b6dad3a85d5ac996c2202421e75608cb584",
    "data/social.csv": "998f0ef86fec77301c3bbb0f4697982cec56633f6fa6283a128e850192a87643",
    "data/context.csv": "eee2f11e0178538128894830319dd27e4c487da53d31b02ea6c0eaa6d4e1fea5",
    "reports/cluster.json": "7e5c473fb7c443e5d94e56533b270b580f8b240bc9aff3fbe52e899bdd544f00",
    "reports/cluster.md": "a90363b9eff7fed4e4b9f666d0133227db4504ba3b2d171b2f6fe09b5e078699",
    "reports/llm.json": "798e7dca93139a2fc53c51e365ebb50ed0cac51a3585945b49ca1704448d06f2",
    "reports/llm.md": "524cf2b8bd82b4c33ff0c4b4fc9faee41aaea5a692fedb79f59492b2893f4589",
    "reports/recommend.json": "c2b5755188b33748421654fc0cc7fd8ca1f505f7f29249a09b2eb8cbc04e6064",
    "reports/recommend.md": "ea2671b353b91a8d446c941d3ce3c7bbccfcc827f687819db000752b5b0ab832",
    "reports/supervised.json": "ae76f2e62917e5b4d914e9c5212461e545dbc07aa3e27a87f7964e6c5a97992d",
    "reports/supervised.md": "457cdf3035db252704df52a21e278b3d1ed3ce98e2e67b9721b1c855eb5bc8b3",
}


def read_lf(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def verify():
    snapshot = {}
    for name, expected in EXPECTED.items():
        # 摘要清单保留 33cd7ed 当时的相对路径，原生成器现归档在 baseline/。
        path = "scripts/baseline/gen_data.py" if name == GENERATOR else name
        content = read_lf(ROOT / path)
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"{path} 的 SHA-256 与 {COMMIT[:7]} 不符，未运行生成器")
        snapshot[name] = content

    rows = {}
    with tempfile.TemporaryDirectory(prefix="course-inputs-") as folder:
        work = Path(folder)
        # 执行刚才核验过的字节，避免再次从工作树读取可能已被改动的脚本。
        (work / "gen_data.py").write_bytes(snapshot[GENERATOR])
        subprocess.run([sys.executable, "-I", "-S", "-B", "gen_data.py",
                        "--seed", str(SEED), "--out", "data"],
                       cwd=work, stdout=subprocess.DEVNULL, check=True)
        for name, content in snapshot.items():
            if name.endswith(".csv"):
                if read_lf(work / name) != content:
                    raise ValueError(f"{name} 与种子 {SEED} 重新生成的内容不符")
                with (work / name).open(encoding="utf-8", newline="") as stream:
                    rows[name] = sum(1 for _ in csv.reader(stream)) - 1
    return {"git_commit": COMMIT, "sha256_lf": EXPECTED, "seed": SEED,
            "regenerated_csv_rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="另与 reports/hparam/course_inputs.json 对照")
    args = parser.parse_args()
    try:
        result = verify()
        if args.check:
            if result != json.loads(ARCHIVE.read_text(encoding="utf-8")):
                raise ValueError("reports/hparam/course_inputs.json 与本次核查不一致")
            print(f"16 个文件与 {COMMIT[:7]} 一致，种子 {SEED} 重建的 6 张表和核查归档均通过比对。")
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"课程输入核查失败，{exc}") from exc


if __name__ == "__main__":
    main()
