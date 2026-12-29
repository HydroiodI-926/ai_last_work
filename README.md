# 课间见 · 校园社群推荐与内容审核平台

本项目基于教师的离线工程改造。学生可以浏览推荐、检索、收藏、发帖和查看自己的审核记录。管理员可查看全站记录、分类统计与审核异常。权限、数据存储和压测方法见[应用说明](docs/campus-app.md)。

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

## 2. 本机演示

```bash
python app/main.py                         # 打开 http://127.0.0.1:8000
```

网址默认只在本机可用。已有 CSV 可直接运行。要重建数据或基线报告，请在独立副本使用 `python scripts/gen_data.py` 和 `python ml/train.py --all`，这些命令会重写同名文件。

1. 学生首次点击“首次使用？开通账号”，选择未开通的模拟编号（建议 `u0025`）并设置至少 8 个字符的演示密码。请勿使用真实校园密码。
2. 在另一个新标签页选择“管理员”或直接打开[管理员登录](http://127.0.0.1:8000/#admin-login)，管理账号自动填入 `admin`，使用环境变量 `APP_ADMIN_PASSWORD` 指定的密码。没有设置时，首次运行自动在本机生成 `runtime/app_state.admin-key.txt`。不要发布这个文件。
3. 在学生端点“发布”提交帖子，到“审核记录”核对原文和证据。拦截或审核异常后可修改重发。在管理员端点击“刷新记录”，可按作者、分类或结果筛选。重启后需要重新登录。

开通、审核和收藏使用 Python 自带的 SQLite，数据保存在本机 `runtime/app_state.db`。重新启动后保留这些记录，登录会话需要重新建立。无需额外安装数据库服务，训练数据仍使用原始 CSV。详见[数据表与恢复说明](docs/campus-app.md#课程数据与本机保存)。

### 推荐流演示

初始数据中，`u0025` 的首条推荐 `i0007` 显示为“摄影协会周末校园外拍招募”。在电脑端点右栏「查看全部」，或在手机端点帖下「查看依据」，可核对历史帖子编号、标题、相似度和贡献值。点照片可查看摄影师和原作品页。

- `app/static/posts.json` 按 `item_id` 给 60 条初始内容补充模拟标题和正文。发布者编号沿用 `data/items.csv` 的 `owner_id`，分类沿用推荐接口的返回值。
- 这份文件只在浏览器中用于展示，不参与训练或排序。推荐接口保留原始标题，历史依据按同一份映射显示。新投稿显示用户原文。若展示文件不可用，页面回退到接口原文。
- `data/texts.csv` 用于文本分类和审核实验，`text_id` 与推荐的 `item_id` 没有对应关系。

在仓库根目录用 `python -m pip install -r tests/requirements.txt` 安装测试依赖。分别执行 `python -m unittest discover -s tests` 和 `node --test tests/test_feed.mjs tests/test_records.mjs`。测试使用临时数据库。可选的[浏览器回归检查](docs/campus-app.md#界面回归)单独运行。运行网站无需 Node.js。

## 3. 目录

```
ml/data.py          数据加载、矩阵构建、切分
ml/supervised.py    逻辑回归 / KNN / 高斯朴素贝叶斯 / CART 决策树
ml/cluster.py       K-Means 与轮廓系数
ml/recommend.py     Popularity / ItemKNN / MF / SocialMF 与 P@K、R@K、冷启动指标
ml/llm_client.py    国内开源大模型统一调用层（mock / local / ollama / dashscope / deepseek / zhipu）
ml/train.py         基线实验入口
app/main.py         FastAPI 后端（登录 / 发布 / 推荐流 / 审核记录）
app/auth.py         学生开通、管理员密码与服务端会话
app/store.py        SQLite 学生凭据、审核记录、动态投稿与收藏
app/static/         前端页面
scripts/gen_data.py 数据生成
reports/            基线实验结果（JSON + Markdown）
docs/实验任务书.md   任务书源文件
```

## 4. 注意

- 报告中出现的每个数字，都应能由 `reports/` 下对应脚本与随机种子复现。
- 代码中若干处实现与注释不一致，属于项目任务的一部分，请自行定位并在报告中说明修正依据。
- D1–D4 实验数据全部由 `scripts/gen_data.py` 合成，禁止替换为公开数据集冒充自建数据。
