# 校园社群大模型推荐与内容审核平台（课程综合项目基线代码）

本代码包是《人工智能》课程综合项目的**起点工程**：可以离线跑通，但故意留了若干与注释不一致的实现，
需要两人一组在两周内完成功能完善、算法超参数实验与大模型模块改造，并据此撰写实验报告。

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
```

## 2. 一键复现

```bash
python scripts/gen_data.py                 # 生成 D1/D2/D3 数据集到 data/
python ml/train.py --all                   # 跑全部基线, 结果写入 reports/
python app/main.py                         # 打开 http://127.0.0.1:8000
```

### 推荐流演示

用默认账号 `u0025` 进入社群。初始数据中，首条推荐 `i0007` 显示为“摄影协会周末校园外拍招募”。展开「推荐依据」可核对历史帖子编号、标题、相似度和贡献值。

- `app/static/posts.json` 按 `item_id` 给 60 条初始内容补充模拟标题和正文。发布者编号沿用 `data/items.csv` 的 `owner_id`，分类沿用推荐接口的返回值。
- 这份文件只在浏览器中用于展示，不参与训练或排序。推荐接口保留原始标题，历史依据按同一份映射显示。新投稿显示用户原文。若展示文件不可用，页面回退到接口原文。
- `data/texts.csv` 用于文本分类和审核实验，`text_id` 与推荐的 `item_id` 没有对应关系。

在仓库根目录运行 `python -m unittest discover -s tests` 可核对帖子覆盖和作者。前端渲染测试另用 `node --test tests/test_feed.mjs`（本次使用 Node.js 24，运行网站无需 Node.js）。

## 3. 目录

```
ml/data.py          数据加载、矩阵构建、切分
ml/supervised.py    逻辑回归 / KNN / 高斯朴素贝叶斯 / CART 决策树
ml/cluster.py       K-Means 与轮廓系数
ml/recommend.py     Popularity / ItemKNN / MF / SocialMF 与 P@K、R@K、冷启动指标
ml/llm_client.py    国内开源大模型统一调用层（mock / local / ollama / dashscope / deepseek / zhipu）
ml/train.py         基线实验入口
app/main.py         FastAPI 后端（登录 / 发布 / 推荐流 / 审核记录）
app/static/         前端页面
scripts/gen_data.py 数据生成
reports/            基线实验结果（JSON + Markdown）
docs/实验任务书.md   任务书源文件
```

## 4. 注意

- 报告中出现的每个数字，都应能由 `reports/` 下对应脚本与随机种子复现。
- 代码中若干处实现与注释不一致，属于项目任务的一部分，请自行定位并在报告中说明修正依据。
- D1–D4 实验数据全部由 `scripts/gen_data.py` 合成，禁止替换为公开数据集冒充自建数据。
