# 校园社群大模型推荐与内容审核平台

本仓库为《人工智能》课程综合项目的统一代码与实验工程，包含分类、聚类、推荐、审核、FastAPI 应用及最终补充实验。当前只在单一仓库维护，不再拆分 A/B 工作树。

## 1. 环境

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt      # 仅 numpy / fastapi / uvicorn
```

大模型后端默认 `mock`（纯离线规则实现），无 GPU、无网络也能跑通全部流程。
接入国内开源大模型时改环境变量即可，代码无需改动：

```bash
# 本地 vLLM 部署 Qwen2.5-7B-Instruct
export LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:8000/v1 LLM_MODEL=Qwen2.5-7B-Instruct

# 本地 Ollama
export LLM_BACKEND=ollama LLM_MODEL=qwen2.5:7b

# 阿里云百炼（Qwen 系列，OpenAI 兼容模式）
export LLM_BACKEND=dashscope LLM_API_KEY=sk-xxx

# DeepSeek（开源权重 + 官方 API）
export LLM_BACKEND=deepseek LLM_API_KEY=sk-xxx

# 智谱 GLM 系列
export LLM_BACKEND=zhipu LLM_API_KEY=sk-xxx

# 讯飞星辰 Spark X2.6（推理型，必须关闭思考）
export LLM_BACKEND=spark LLM_API_KEY=ak-xxx LLM_THINKING=0
```

## 2. 复现当前补充实验

原始 `data/*.csv` 与 `reports/` 历史结果保持冻结，不要为复现实验直接覆盖它们。当前补充结果写入 `results/`、`figures/` 和 `screens/`：

```bash
python scripts/experiment_classification.py   # 675 条训练池内原文/句式分组验证
python scripts/experiment_recommendation.py   # 留出种子 42–51，初始化固定 42
python scripts/experiment_evidence.py         # 聚类、审核分组与推荐解释
python scripts/experiment_performance.py      # 最终代码 18 进程、4320 请求性能复测
python scripts/plot_experiments.py            # 需要 requirements-experiments.txt
python scripts/summarize_results.py           # 生成 results/README.md 与文件哈希
python scripts/run_final_tests.py             # 完整回归并保存原始日志
python scripts/run_llm_experiment.py --backend mock --out reports/llm/day-06-mock
python scripts/run_llm_experiment.py --backend spark --out reports/llm/day-06-spark
python scripts/analyze_llm_experiment.py reports/llm/day-06-spark
python verify.py                              # 最终文件、数据、版本与语义验收
python verify.py --repo .                     # models/recommend/evidence/replay 四阶段复跑
python verify.py --repo . --only recommend    # 也可单独复跑一个阶段
```

<<<<<<< HEAD
### 推荐流演示

用默认账号 `u0025` 进入社群。初始数据中，首条推荐 `i0007` 显示为“摄影协会周末校园外拍招募”。展开「推荐依据」可核对历史帖子编号、标题、相似度和贡献值。

- `app/static/posts.json` 按 `item_id` 给 60 条初始内容补充模拟标题和正文。发布者编号沿用 `data/items.csv` 的 `owner_id`，分类沿用推荐接口的返回值。
- 这份文件只在浏览器中用于展示，不参与训练或排序。推荐接口保留原始标题，历史依据按同一份映射显示。新投稿显示用户原文。若展示文件不可用，页面回退到接口原文。
- `data/texts.csv` 用于文本分类和审核实验，`text_id` 与推荐的 `item_id` 没有对应关系。

在仓库根目录运行 `python -m unittest discover -s tests` 可核对帖子覆盖和作者。前端渲染测试另用 `node --test tests/test_feed.mjs`（本次使用 Node.js 24，运行网站无需 Node.js）。
=======
最终数值与边界见 `results/README.md`；真实页面证据见 `screens/04-blocked.png`、`05-logs.png`、`06_c04_mock.png`、`07_longtext_highlight.png`、`08_newitem_reason.png`。

启动应用：`python app/main.py`，打开 `http://127.0.0.1:8000`。默认 mock 会在页面上明确标为“离线规则后端”，不会冒充在线 Qwen。
>>>>>>> 7538889 (完善实验)

## 3. 目录

```
ml/data.py          数据加载、矩阵构建、切分
ml/supervised.py    逻辑回归 / KNN / 高斯朴素贝叶斯 / CART 决策树
ml/cluster.py       K-Means 与轮廓系数
ml/recommend.py     Popularity / ItemKNN / MF / SocialMF 与 P@K、R@K、冷启动指标
ml/llm_client.py    大模型统一调用层（mock / local / ollama / dashscope / deepseek / zhipu / spark）
ml/train.py         基线实验入口
app/main.py         FastAPI 后端（登录 / 发布 / 推荐流 / 审核记录）
app/static/         前端页面
scripts/gen_data.py 数据生成
reports/            历史基线实验结果（只读保留）
results/            当前补充实验原始结果与汇总
figures/            由 results/ 实际输出绘制的图
screens/            真实页面验收截图
verify.py           单仓库最终一致性验收入口
docs/实验任务书.md   任务书源文件
```

## 4. 注意

<<<<<<< HEAD
- 报告中出现的每个数字，都应能由 `reports/` 下对应脚本与随机种子复现。
- 代码中若干处实现与注释不一致，属于项目任务的一部分，请自行定位并在报告中说明修正依据。
- D1–D4 实验数据全部由 `scripts/gen_data.py` 合成，禁止替换为公开数据集冒充自建数据。
=======
- 报告中的每个数字都应能由 `reports/`（历史）或 `results/`（当前补充）的脚本、配置和随机种子复现；两类数据不得混写。
- 原始 CSV 不重新生成、不覆盖；历史 JSON/图和 round5 P95 数据保留，当前性能结果单独放在 `results/performance.json` 与 `results/perf_raw/`。
- 本项目数据全部由 `scripts/gen_data.py` 合成，禁止替换为公开数据集冒充自建数据。
>>>>>>> 7538889 (完善实验)
