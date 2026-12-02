# AI Banking Agent 1120

本目录包含网页前端、Dashboard 和 A 股研究回放。网页保留演示账户切换、个性化日历、预算和账本日期对齐。在「Wind 市场研究 → A 股量化研究」可查看 6 只沪深股票、20 个历史交易日的样本外预测和模型组合权重。

## 启动网页

使用 Windows x64、Python 3.11 或以上和 Node.js 18 或以上，并在启动器使用的 Python 环境安装 `numpy` 和 `pandas`。准备已有的 [1102.ver3 便携版](../releases/AI_Banking_Agent_1102.ver3.zip)，将其 `最新版本/model-assets` 和 `最新版本/training/lora-finance-qwen05b-full/adapter-qwen2.gguf` 放到本版相同的相对位置。启动器按本版清单核验资产。

双击 `01_启动演示.bat`。模型就绪后打开 [银行工作台](http://127.0.0.1:8820/)。如需指定 Python 解释器，请设置 `BANKING_PYTHON`。

## 启动 Dashboard

从本目录执行以下命令。加上 `-- --classic` 可直接进入经典模拟账户。

```powershell
python -m pip install -r Dashboard/requirements.txt
python -m streamlit run Dashboard/dashboard_ui.py --server.address 127.0.0.1
```

## 验收和历史回放

从本目录的 `最新版本` 执行以下命令。A 股研究使用 `cn_quant/snapshot` 下的冻结历史预测。已有 `cn_factor_v2` 研究输出时，可在本机设置 `BANKING_CN_QUANT_RUN` 为该运行目录，重启网页服务后使用该输出。

```powershell
python -X utf8 -B -m unittest discover -s tests
python -X utf8 -B run_frontend_checks.py
```

本地 Git 提交验收入口见 [AGENTS.md](../AGENTS.md)。
