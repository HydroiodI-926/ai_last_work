#!/usr/bin/env bash
# 用独立输出目录运行当前实现，不覆盖课程下发的 CSV 与原始结果。
set -eu
cd "$(dirname "$0")/.."
python scripts/check_course_inputs.py --check
python scripts/check_corrections.py --check
python scripts/gen_data.py --out replay/data --seed 20260101
python ml/train.py --all --data replay/data --out replay/baseline
echo "本轮结果位于 replay/baseline/。启动服务请运行 python app/main.py"
