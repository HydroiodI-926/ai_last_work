# 课间见 · 校园社群大模型推荐与内容审核平台

本仓库为《人工智能》课程综合项目的统一代码与实验工程，包含分类、聚类、推荐、审核、FastAPI 应用及最终补充实验。学生可查看个性化推荐、收藏、发布和核对自己的审核结果。管理员可按作者、分类和发布状态核查全站记录。

## 1. 环境

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt    # 包含投稿图片处理所需的 Pillow
```

大模型后端默认 `mock`（正式 N，离线规则和字符规范化），无 GPU、无网络也能跑通全部流程。
接入真实模型时，可按后端设置环境变量。

```bash
# 本地 vLLM 使用端口 8001，网页使用 8000
export LLM_BACKEND=local LLM_BASE_URL=http://127.0.0.1:8001/v1 LLM_MODEL=Qwen2.5-7B-Instruct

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

默认仅在本机提供服务。仓库已包含实验所需的 CSV。默认审核方式是 mock，界面标为“离线审核”。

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
- `data/texts.csv` 中的 900 条群消息仅用于分类与审核实验。网页只展示预置帖和实际投稿的审核记录。使用 `python scripts/check_audit_disagreements.py --check` 可在本地复核旧版离线规则与原标签的 180 条分歧。
- 作者和管理员可通过审核记录确认删除帖子。已删除的帖子退出推荐、搜索和收藏，保留原始审核记录。删除仅作用于本机应用，不改写训练数据。

在仓库根目录用 `python -m pip install -r tests/requirements.txt` 安装测试依赖。分别执行 `python -m unittest discover -s tests` 和 `node --test tests/test_feed.mjs tests/test_records.mjs`。测试使用临时数据库。可选的[浏览器回归检查](docs/campus-app.md#界面回归)单独运行。运行网站无需 Node.js。

## 3. 复现当前补充实验

### 快速核对算法

| 问题 | 网页与离线实验的区别 | 复现材料 |
|---|---|---|
| 消息属于什么类别 | 四种分类器做离线比较，逻辑回归按训练与验证划分选参 | [模型和数据](reports/hparam/model_facts.json) |
| 怎么分群 | 用二值互动向量做 K-Means，分群不决定网页频道 | [按 k 汇总](reports/hparam/kmeans/summary_by_k.csv) |
| 怎么推荐 | 网页用 ItemKNN，冷启动 SocialMF 为另组实验 | [冷启动](reports/rec/variants/summary.csv)与[旧帖稳定性](reports/rec/stability.json) |
| 怎么审核 | 默认 N 运行上下文规则与字符规范化，扩展 D 单列，独立于网站 | [原文与扰动](reports/llm/course_check.json) |
| 如何核对标注 | 按消息编号对齐两人各自标注的 93 条消息 | [输入与结果](reports/label_agreement/review/README.md) |

**正式课程流程**　从仓库根目录执行。以下命令不写回原件，移除 `extensions/` 后仍可运行。

```bash
python scripts/check_course_inputs.py --check
python scripts/check_corrections.py --check
python scripts/check_annotation_pair.py --check
python scripts/check_model_facts.py --check
python scripts/check_audit_disagreements.py --check
python scripts/check_course_audit.py --check
python scripts/check_recommend_stability.py --check
```

第一条用归档生成器重建六张原表，核对首次提交中的 16 份文件。第二条运行修正后的生成器，逐行检查时间、晚间和周末字段，再重算分类特征及推荐目标的对照实验。故障定位和修正依据见[程序检查记录](docs/defect_ledger.md)，完整命令见[复现索引](docs/reproduction.md)。

### 原程序与修正后的实验

- 原程序的推荐记录在 15、25、40 轮下分别复算。社交项方向、批量训练与全矩阵重构分别对照。当前 `ml/train.py --all` 默认进行 40 轮全矩阵训练。仅比较社交项方向时使用 `python ml/train.py --recommend --objective positive --out replay/positive`。
- KNN 分类在第 k 位出现同距样本时纳入全部同距票，平票按类别编号。ItemKNN 选取相似帖时，同分按帖子编号升序。
- 审核报告分列全部消息中的非空摘录和判为风险的消息中可按下标定位的证据。未判出风险时，定位率留空。

### 历史审核和分组验证

完整克隆仓库后，可离线运行下列命令。前两条从本地 Git 历史载入带有固定摘要的旧代码。星火使用已存的 200 条结果，不发起云端请求。

```bash
python -B scripts/eval_audit.py --check
python -B scripts/check_spark_archive.py --check
python -B reports/report_checks/classifiers.py --check
```

旧版 KNN、ItemKNN 的同分样本可能因运算环境改变顺序。检查会显示本机结果，并按存档的同分近邻下标重算原实验。当前算法以完整输入独立计算，所有指标均须通过核对。见[复查细节](docs/reproduction.md)。

### 数据生成与读取

运行 `python scripts/gen_data.py` 后，六张新表写入 `replay/data/`。新表将互动时间按分钟计算，分别提供 `is_evening` 和 `is_weekend`。直接执行 `python ml/train.py --all` 或 `python app/main.py` 时，读取程序会核对原始互动表和情境表的摘要，在内存中得到相同的结果。生成种子为 20260101，原表和修正表的 5,290 对用户与帖子、900 条群消息及其原标签全部一致。

要检查未修正的输入，可使用 `load_all("data", raw=True)`。原生成器按首次提交保存在 `scripts/baseline/gen_data.py`，由核查脚本在临时目录中运行。

**扩展研究**　240 条补充训练材料与此前开发、测试样例都放在 `extensions/audit/`。它们不参与正式拟合与选参。扩展 D 的正确分类数 64/100 不能当作正式 N 的 48/100。规则设计曾参考过补充用例。人工核对和 AI 辅助合成分别说明，见[实验记录](docs/audit-generalization.md)。

```bash
python scripts/compare_audit.py --check
python scripts/train_audit.py --check
python scripts/evaluate_audit_generalization.py --check
python -m unittest extensions.audit.test_extended
```

### 重建实验输出

请在独立副本中运行以下命令，保留原始 `data/*.csv` 和已提交的实验记录。性能复测脚本仅在它启动的本机子进程中启用只读推荐压测模式，使用离线审核和空白内存库。日常演示使用默认登录模式。

```bash
python scripts/gen_data.py --out replay/data --seed 20260101
python ml/train.py --all --data replay/data --out replay/baseline
python scripts/search_lr.py --out replay/hparam
python scripts/search_kmeans.py --out replay/hparam
python scripts/selection_stability.py --out replay/hparam
python scripts/experiment_classification.py   # 675 条训练池内原文/句式分组验证
python scripts/experiment_recommendation.py   # 留出种子 42–51，初始化固定 42
python scripts/eval_recommend.py --data data --original reports/rec/original/recommend_original.py --out replay/rec
python scripts/experiment_evidence.py         # 聚类、审核分组与推荐解释
python scripts/experiment_performance.py      # 最终代码 18 进程、4320 请求性能复测
python scripts/plot_experiments.py            # 需要 requirements-experiments.txt
python scripts/run_final_tests.py             # 完整回归并保存原始日志
python scripts/run_llm_experiment.py --backend mock --out replay/mock
python scripts/analyze_llm_experiment.py replay/mock
python verify.py --repo .                     # models/recommend/evidence/replay 四阶段复跑
python verify.py                              # 文件、数据、版本与语义验收
python scripts/summarize_results.py           # 按复跑回执生成汇总与摘要
```

审核输出目录须使用新路径。已有 Spark 数据可在本地复算，运行上述命令不会发起付费请求。重新调用外部模型需要单独配置，见 [Spark 实验说明](docs/llm_spark_experiment.md)。

历史补充实验数值与适用范围见 [实验汇总](results/README.md)。`screens/04-blocked.png` 至 `screens/08_newitem_reason.png` 记录的是改版前的验收界面。当前界面的检查方法见[应用说明](docs/campus-app.md#界面回归)。

静态验收会核对推荐解释和压测时的源码摘要。记录中的提交号是复测时的 Git 基点，另有文件内容摘要用于核对未提交工作树。复测请在独立副本依次运行 `python scripts/experiment_evidence.py`、`python scripts/experiment_performance.py` 和 `python verify.py`。引用 P95 时要注明对应的代码版本、环境和并发档位。

## 4. 目录

```
ml/data.py          数据加载、矩阵构建、切分
ml/supervised.py    逻辑回归 / KNN / 高斯朴素贝叶斯 / CART 决策树
ml/cluster.py       K-Means 与轮廓系数
ml/recommend.py     Popularity / ItemKNN / MF / SocialMF 与 P@K、R@K、冷启动指标
ml/llm_client.py    大模型统一调用层（mock / local / ollama / dashscope / deepseek / zhipu / spark）
ml/train.py         运行分类、聚类、推荐和审核实验
app/main.py         FastAPI 后端（登录 / 发布 / 推荐流 / 审核记录）
app/auth.py         学生开通、管理员密码与服务端会话
app/store.py        本机账号校验信息、审核记录和收藏
app/static/         前端页面
scripts/gen_data.py 数据生成
reports/            根目录保留历史基线，子目录存放分类、推荐、审核等实验记录
extensions/audit/   单独的扩展训练、权重、合成场景及测试，课程版无需加载
results/            当前补充实验原始结果与汇总
figures/            由 results/ 实际输出绘制的图
screens/            真实页面验收截图
verify.py           单仓库最终一致性验收入口
docs/实验任务书.md   任务书源文件
```

## 5. 注意

- 报告中的每个数字都应能由 `reports/`（历史）或 `results/`（当前补充）的脚本、配置和随机种子复现。两类数据需分别标注。
- 原始 CSV 不重新生成、不覆盖。历史 JSON/图和 round5 P95 数据保留，当前性能结果单独放在 `results/performance.json` 与 `results/perf_raw/`。
- 课程原表中的误点标记和换句式标签用于噪声分析，正式评分沿用原标签。额外用例及其用途分别列出，不能替换课程数据或冒充独立人工标注。
- 任务书第一节和第四节要求定位、验证并修正程序与注释的差异，报告需逐项说明原因及依据。
