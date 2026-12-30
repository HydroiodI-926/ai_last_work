# 课间见 · 校园社群大模型推荐与内容审核平台

本仓库为《人工智能》课程综合项目的统一代码与实验工程，包含分类、聚类、推荐、审核、FastAPI 应用及最终补充实验。学生可查看个性化推荐、收藏、发布和核对自己的审核结果。管理员可按作者、分类和发布状态核查全站记录。

## 1. 环境

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt    # 包含投稿图片处理所需的 Pillow
```

大模型后端默认 `mock`（纯离线规则实现），无 GPU、无网络也能跑通全部流程。
接入真实模型时，可按后端设置环境变量。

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

## 2. 本机演示

```bash
python app/main.py                         # 打开 http://127.0.0.1:8000
```

默认仅在本机提供服务。仓库已包含实验所需的 CSV。默认审核方式是 mock，界面标为“离线规则”。

1. 学生首次点击“首次使用？开通账号”，选择未开通的模拟编号（建议 `u0025`）并设置至少 8 个字符的演示密码。请勿使用真实校园密码。
2. 在另一个新标签页选择“管理员”或直接打开[管理员登录](http://127.0.0.1:8000/#admin-login)，管理账号自动填入 `admin`，使用环境变量 `APP_ADMIN_PASSWORD` 指定的密码。没有设置时，首次运行自动在本机生成 `runtime/app_state.admin-key.txt`。不要发布这个文件。
3. 学生点“发布”，填写正文，可加标题和一张图片。审核只针对文字，图片仅检查文件格式与大小。到“审核记录”核对原文和证据。拦截或审核异常后可修改重发。在管理员端点击“刷新记录”，可按作者编号、帖子编号、来源、分类或结果筛选。重启后需要重新登录。

开通、审核和收藏使用 Python 自带的 SQLite，数据保存在本机 `runtime/app_state.db`。重新启动后保留这些记录，登录会话需要重新建立。无需额外安装数据库服务，算法实验读取固定版本的 CSV。应用内的发帖与收藏不会回写训练输入。详见[数据表与恢复说明](docs/campus-app.md#课程数据与本机保存)。

### 推荐流与审核演示

“为你推荐”使用 ItemKNN 和新帖优先规则。频道和搜索默认列出所有匹配帖，打开“只看推荐”后只显示本次推荐中匹配的内容。点“查看依据”核对排序方式。

在管理员的全站审核页输入 `u0100` 或 `i0007`，可对照下方示例的原作者、正文和配图。原始目录有 60 条预置帖、53 位原作者。预置帖保持原有公开状态，标明启动时的离线复核结果。新投稿另按实际提交时间和审核结果显示。

初始数据中，`u0025` 的首条推荐 `i0007` 显示为“摄影协会周末校园外拍招募”。在电脑端点右栏「查看全部」，或在手机端点帖下「查看依据」，可核对历史帖子编号、标题、相似度和贡献值。点照片可查看摄影师和原作品页。

- `app/static/posts.json` 按 `item_id` 给 60 条初始内容补充模拟标题和正文。发布者编号沿用 `data/items.csv` 的 `owner_id`，分类沿用推荐接口的返回值。
- 推荐流与预置帖复核按同一编号读取这份文案，不参与训练或排序。推荐接口保留原始标题，历史依据按同一份映射显示。新投稿显示用户原文。若展示文件不可用，页面回退到接口原文。
- 管理员可开“标注语料”核对 `data/texts.csv` 的 900 条群消息和盲标样本。它们用于文本分类和审核实验，`text_id` 与推荐的 `item_id` 没有对应关系。
- 作者和管理员可通过审核记录确认删除帖子。已删除的帖子退出推荐、搜索和收藏，保留原始审核记录。删除仅作用于本机应用，不改写训练数据。

在仓库根目录用 `python -m pip install -r tests/requirements.txt` 安装测试依赖。分别执行 `python -m unittest discover -s tests` 和 `node --test tests/test_feed.mjs tests/test_records.mjs`。测试使用临时数据库。可选的[浏览器回归检查](docs/campus-app.md#界面回归)单独运行。运行网站无需 Node.js。

## 3. 复现当前补充实验

请在独立副本中运行以下命令，保留原始 `data/*.csv` 和已提交的实验记录。性能复测脚本仅在它启动的本机子进程中启用只读推荐压测模式，使用离线审核和空白内存库。日常演示使用默认登录模式。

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

补充实验数值与适用范围见 [实验汇总](results/README.md)。`screens/04-blocked.png` 至 `screens/08_newitem_reason.png` 记录的是改版前的验收界面。当前界面的检查方法见[应用说明](docs/campus-app.md#界面回归)。

静态验收会核对压测时的源码摘要。更新应用或模型代码后，请在复现副本中先运行 `python scripts/experiment_performance.py`，再执行 `python verify.py`。引用 P95 时要注明对应的代码版本、环境和并发档位。

## 4. 目录

```
ml/data.py          数据加载、矩阵构建、切分
ml/supervised.py    逻辑回归 / KNN / 高斯朴素贝叶斯 / CART 决策树
ml/cluster.py       K-Means 与轮廓系数
ml/recommend.py     Popularity / ItemKNN / MF / SocialMF 与 P@K、R@K、冷启动指标
ml/llm_client.py    大模型统一调用层（mock / local / ollama / dashscope / deepseek / zhipu / spark）
ml/train.py         基线实验入口
app/main.py         FastAPI 后端（登录 / 发布 / 推荐流 / 审核记录）
app/auth.py         学生开通、管理员密码与服务端会话
app/store.py        本机账号校验信息、审核记录和收藏
app/static/         前端页面
scripts/gen_data.py 数据生成
reports/            历史基线实验结果（只读保留）
results/            当前补充实验原始结果与汇总
figures/            由 results/ 实际输出绘制的图
screens/            真实页面验收截图
verify.py           单仓库最终一致性验收入口
docs/实验任务书.md   任务书源文件
```

## 5. 注意

- 报告中的每个数字都应能由 `reports/`（历史）或 `results/`（当前补充）的脚本、配置和随机种子复现。两类数据需分别标注。
- 原始 CSV 不重新生成、不覆盖。历史 JSON/图和 round5 P95 数据保留，当前性能结果单独放在 `results/performance.json` 与 `results/perf_raw/`。
- 本项目数据全部由 `scripts/gen_data.py` 合成，禁止替换为公开数据集冒充自建数据。
- 对工程实现与注释不一致的地方，需在报告中说明问题和修正依据。
