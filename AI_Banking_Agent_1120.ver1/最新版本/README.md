# AI Banking Agent 1120 运行源码

网页启动与模型资产准备见 [1120 使用说明](../README.md)。

- `web/` 是银行工作台和市场研究面板。
- `first_agent/` 与 `security_integration/` 提供本地银行会话和安全执行入口。
- `cn_quant/` 提供 A 股策略源码和网页回放快照。
- `tests/` 与 `tests_frontend/` 提供后端和前端回归。

```powershell
python -X utf8 -B -m unittest discover -s tests
python -X utf8 -B run_frontend_checks.py
```
