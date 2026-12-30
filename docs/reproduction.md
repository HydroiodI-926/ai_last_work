# 课间见 · 现场复现与实验索引

本轮报告使用 `feat/preset-reviews` 的 `4ef1e04` 加本地修改。复现本轮结果请使用配套的工作树。仅检出这个提交会得到上一版。本文命令均在仓库根目录执行。先在独立虚拟环境中安装依赖，本次使用 Python 3.14.0、NumPy 2.5.2。运行离线审核不需要调用付费接口。

```powershell
python -m pip install -r tests/requirements.txt
$env:LLM_BACKEND = 'mock'
```

macOS 或 Linux 的环境设置为 `export LLM_BACKEND=mock`。若环境中未配置后端，默认使用 mock。仅绘图时还需 `python -m pip install -r requirements-experiments.txt`。

## 先抽两项实测

```text
python -B scripts/check_course_inputs.py --check
python -B scripts/check_corrections.py --check
python -B scripts/check_model_facts.py --check
python -B scripts/check_course_audit.py --check
```

1. 第一条把 16 个保护文件与首次 Git 快照 `33cd7ed` 记录的摘要比较，统一换行符，在临时目录用种子 20260101 重建六表。生成器的原始路径仍记为 `scripts/gen_data.py`，核对时从 `scripts/baseline/gen_data.py` 读取原样副本。
2. 第二条检查新生成的六表与实际加载结果是否一致，包含时间单位、字段含义、互动矩阵、30 次留出以及 900 行文本。分类和推荐两组额外对照见[修正实验](../reports/report_checks/corrections.json)。
3. 分类与聚类见[模型核对结果](../reports/hparam/model_facts.json)。分类划分种子 7，验证划分种子 20261217。lr02 在 225 行中命中 205 行，Macro-F1 为 0.899862。训练池已见过测试行的全部原文，因此需要同时看分组留出。聚类种子 42、k=2 时两簇分别为 169 和 151 人，轮廓系数 0.143228。
4. 审核见[课程版结果](../reports/llm/course_check.json)。按原文件顺序取 D2 前 200 条，旧规则 A 与原标签相同 165 条，课程版 N 为 179 条，Macro-F1 为 0.879685。分别加入全角与空格、间隔点后，N 的预测均有 200/200 与扰动前相同。预测不变只说明能抵抗这些格式变化。全量 900 行中，N 有 482 条风险证据能在原文定位。课程数据训练的补判 F 未改变 N 的预测，网页采用 N。

## 标注和推荐

```text
python -B scripts/check_annotation_pair.py --check
python -B scripts/check_audit_disagreements.py --check
python -B scripts/check_recommend_stability.py --check
python -B verify.py
```

- [标注配对](../reports/label_agreement/review/README.md)按消息编号对齐两人分别标注的 93 条消息。取前 200 行，按完全相同的原文去重。首次标注中 88 条一致，κ 为 0.926691。
- [180 条分歧](../reports/llm/mock_disagreements.json)比较旧规则与原标签，按生成句式归因。模板意图不能替代人工金标。
- [推荐稳定性](../reports/rec/stability.json)使用 D1 全量用户，不抽样。依次追加 1、2、11 条无互动投稿，核对新帖占位后的旧帖顺序、分数和依据。四位小数排序和未舍入排序单列。核对时同时显示本机旧排序和按实验当天同分顺序重放的结果。
- `verify.py` 检查数据、结果、源码摘要和响应语义。还会按拟合消息编号重建每折词表，检查推荐依据中的时间是否已按分钟修正。性能数据或推荐实现变动时应在副本重新测量。

## 跨电脑复查旧排序

复核表 15a 和第 5.1 节时，先核对原版的同分选择能否由当前距离和相似度产生。存档中的 `legacy_neighbors` 只保存当时的下标。KNN 使用种子 7 的训练行顺序，ItemKNN 使用帖子列顺序。检查会拒绝缺项、越界、重复或跨过同分边界的下标，重新计算预测、列表与得分。旧算法在本机的直接运行值同时打印。修正后的算法仍独立计算并逐项核对。表 13 采用整数命中数和实际分母计算各轮数据，汇总后保留六位小数。

表 15b 以帖子编号升序作为同分规则。第 6.6 节另用旧排序对照，先过滤训练集已互动的帖子，再按历史记录核对第十位并列的候选。运行下列命令会同时显示当前环境的旧排序结果、按历史下标重放的结果和按编号排序的结果。三个数字的含义不同。默认使用四个进程处理互相独立的划分，可追加 `--jobs 1` 串行复算。

```text
python -B reports/report_checks/cold_start.py --check
```

## 在本地复算历史审核

```text
python -B scripts/eval_audit.py --check
python -B scripts/check_spark_archive.py --check
python -B reports/report_checks/classifiers.py --check
```

- 表 18 用 Git 中的 `33cd7ed`、`c08a9c5` 两份审核代码处理原语料前 200 条。程序先核对源码和消息编号摘要，再比对原文、标签、预测、证据及位置等全部字段。去掉 `--check` 可另写到 `replay/audit-evidence/`。只汇总既有记录时用 `scripts/experiment_evidence.py`。
- 表 19 的实测日期是 12 月 29 日。当时的校验和关键词回退代码保存在 `96c491a`。第二条命令从 Git 历史加载该版本，按消息编号复算，再让当前代码校验同一批已保存字段。记录见 [spark_history.json](../reports/report_checks/spark_history.json)。没有联网调用，不能据此推出新请求重试后的最终结果。
- 前两项需要完整 Git 历史。在有完整仓库的机器上可断网运行。仅下载网站提供的源码 ZIP 会缺少历史提交。
- 表 12b 由第三条命令复算，结果见 [classifiers.json](../reports/report_checks/classifiers.json)。四种模型、四种设置和九次划分共 144 次，不重新选择测试集上的参数。

## 单独比较文本特征和推荐目标

```text
python -B ml/train.py --supervised --features binary --out replay/binary
python -B ml/train.py --recommend --objective positive --out replay/positive
python -B ml/train.py --recommend --objective masked --out replay/masked
python -B ml/train.py --recommend --objective full --out replay/full
python -B scripts/check_corrections.py --check
```

前四条用于查看固定划分下的结果。最后一条复算报告中的分组实验，正式结果仍以原始标签计分。训练集之外出现的新字符不增加特征列。

- 文本特征可选单字计数 `count`、单字出现 `binary`、单字及相邻双字计数 `bigram`。按句式留出四折，固定学习率 0.1、L2 系数 0.0001、训练 400 轮。另一次对照仅把各折拟合消息的训练目标改成生成句式所属类别。验证标签、消息编号和文本不变。
- MF 与 SocialMF 默认使用 `full`，每轮用同一份向量算出梯度，再同步更新。选项 `positive` 保留逐条正反馈更新，单独比较社交项的方向。`masked` 和 `full` 均为批量梯度下降，分别只计算正反馈误差和计算全矩阵误差。二者使用同一初值、学习率 0.01、L2 系数 0.05、16 维、40 轮。SocialMF 的社交系数为 0.6。用种子 52 至 71 留出，按未舍入分数降序、同分按编号升序，每次评估 20 人的 200 个推荐位。网页继续采用 ItemKNN。

### 报告中推荐数值的来源

| 对照 | 执行方式与范围 |
|---|---|
| 原程序的训练轮数（表 1a） | `scripts/check_corrections.py --check` 调用归档原模型。固定种子 42，15、25、40 轮的 MF / SocialMF 整体 P@10 分别为 0.1659 / 0.1569、0.1709 / 0.1528、0.1781 / 0.1422 |
| 社交项的符号（表 13、表 14、表 15b） | `experiment_recommendation.py`、`eval_recommend.py` 与 `cold_start.py` 都明确指定逐条更新。单次对照使用原版排序，重复留出按帖子编号处理同分 |
| 批量梯度与重构范围（表 15c） | 运行 `scripts/check_corrections.py --check`。固定初始化、更新方式和 20 次划分，比较仅正反馈和全矩阵。单次实验的指标可用 `ml/train.py --recommend` 查看 |

用旧生成器的其他种子做对照时，旧表按原样加载可用 `load_all(path, raw=True)`。已知原时间单位有偏差时可用 `load_all(path, legacy_minutes=True)`。修正后的新表无需指定参数。

固定划分种子 42 时，默认全矩阵 SocialMF 的整体 P@10 为 0.2097，冷启动为 0.055。逐条正反馈更新分别为 0.1950 和 0.030。表 14 的同组类别先验也得到 0.055，属于另一个方法。表 15c 的 0.04075 来自 20 轮全矩阵实验。

## 从原始输入重建

用当前工作树的独立副本，保留 Git 历史和本地修改。以下命令会刷新派生文件。为保护原件，生成器和两种搜索显式写入 `replay/`。审核命令请使用新目录，已有同名实验时给下列两条命令指定相同的新路径。实验和演示无需用户自己的数据库、密码文件或外部服务密钥。

```text
python scripts/gen_data.py --out replay/data --seed 20260101
python ml/train.py --all --data replay/data --out replay/baseline
python scripts/search_lr.py --out replay/hparam
python scripts/search_kmeans.py --out replay/hparam
python scripts/selection_stability.py --out replay/hparam
python scripts/eval_recommend.py --data data --original reports/rec/original/recommend_original.py --out replay/rec
python scripts/experiment_classification.py
python scripts/experiment_recommendation.py
python scripts/run_llm_experiment.py --backend mock --out replay/mock
python scripts/analyze_llm_experiment.py replay/mock
python scripts/experiment_evidence.py
python scripts/experiment_performance.py
python scripts/run_final_tests.py
python verify.py --repo .
python verify.py
python scripts/summarize_results.py
```

| 实验 | 复核条件 | 对应证据 |
|---|---|---|
| 分类与聚类 | [搜索配置](../configs/hparam.json)，聚类种子 42 至 46。分组实验只用训练池 | [搜索日志](../reports/hparam/)、[分组结果](../results/classification_summary.json)、[聚类轨迹](../results/kmeans_iterations.csv) |
| 冷启动 | 单次种子 42，分母为 20 人 × 10 位。十次留出用 42 至 51，初始化固定 42 | [单次版本对照](../reports/rec/variants/summary.csv)、[逐次输出](../results/rec_runs.csv) |
| 审核与解释 | 固定前 200 条与全量 900 条分别统计。Spark 历史 200 条共 270 次调用含重试，170 条成功，30 条降级 | [历史存档](../reports/llm/day-06-spark/)、[本地审核](../results/moderation.json)、[推荐理由](../results/reasons.json) |
| 性能 | 留出本机端口 8021、8022。并发 1、4、8 分别比较开关，18 个进程、4,320 次 GET、2,160 组响应配对 | [摘要](../results/performance.json)、[原始请求](../results/perf_raw/)、[分层表](../results/perf_slices.csv)、[批量接口核对](../reports/day-06/c01-c04-http.final.json) |
| 全流程 | `verify.py --repo .` 依次复跑 models、recommend、evidence 和 replay。检查退出码和 different_outputs | [运行记录](../runs/)、[静态检查](../results/final_verification.json)、[汇总](../results/README.md) |

如需重画结果图，安装绘图依赖后运行 `python scripts/plot_experiments.py`。延迟取决于设备和并发档位，不能把客户端和服务端 P95 相加。历史 Spark 只查留存记录，上述命令不会重新请求 Spark。

## 网站和回归

运行 `python app/main.py`，打开 [学生端](http://127.0.0.1:8000/) 与另一个标签页的[管理员端](http://127.0.0.1:8000/#admin-login)。空库中先开通 u0025，自设至少 8 个字符的演示密码。管理员账号 admin 使用环境变量 APP_ADMIN_PASSWORD 或首次运行在本机生成的 runtime/app_state.admin-key.txt。勿分享密码、数据库或令牌。重启后重新登录。详细步骤见[应用说明](campus-app.md)。

初始 60 条预置帖来自 D1，900 条 D2 群消息用于实验。尝试查看推荐依据、发布一条正常邀请、检查公开状态、核对拦截原文，再在管理员端按作者筛选。图片只检查格式与大小。普通演示会修改本地 SQLite，自动测试使用隔离数据库。

```text
python -B -m unittest discover -s tests
node --test tests/test_feed.mjs tests/test_records.mjs
node tests/check_campus_ui.cjs
```

浏览器回归需 Node.js、Playwright 和 Chromium，见[环境指引](campus-app.md#界面回归)。本轮有 [191 项核心 Python 测试](../results/unittest-final.log)、[22 项 Node 测试](../reports/day-06/node-final.log)和 [350 组浏览器检查](../reports/day-06/browser-final.log)。

## 可选扩展

仅在保留 `extensions/audit/` 时执行以下命令。D 的 240 条补充训练消息和 108 条开发例单列，未纳入课程版拟合和选参。规则开发期间看过部分补充用例，测试范围见[扩展实验记录](audit-generalization.md)。

```text
python scripts/compare_audit.py --check
python scripts/train_audit.py --check
python scripts/evaluate_audit_generalization.py --check
python -B -m unittest extensions.audit.test_extended
```
