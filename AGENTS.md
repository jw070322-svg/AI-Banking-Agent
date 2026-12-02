# AI Banking 本地提交约定

本约定适用于本仓库的所有本地分支和链接工作树。旧分支可用 `git show main:AGENTS.md` 查阅。提交规则来自历史提交 `9759ea1` 和 `2bec68b`。

## 按任务保存改动

1. 开工时用 `git worktree list` 核对工作树与具名分支，记录起点 HEAD、模块、版本目录和本任务的文件范围。用 `git status --short --branch --untracked-files=all`、`git diff --name-status` 和 `git diff --cached --name-status` 核对已有改动与暂存。
2. 每完成一个可验证阶段，以及切换任务、分支、交接或结束会话前，将本任务改动保存到当前本地分支。尚在进行的工作以 `Checkpoint` 提交，交接写明完成项、待办、已验证的阶段目标和接续入口。没有本任务改动时跳过提交。
3. 按明确路径暂存源码、配置、测试和交接。审阅暂存差异，执行 `git diff --cached --check`。其他任务的文件与暂存须保留其归属。真实客户数据、账户文件、密钥、浏览器会话证据与本地运行产物保留在本地。
4. 其他工作树已有相同成果时，用 `git branch --contains <提交号>` 和 `git diff <提交号> -- <路径>` 核对并复用原提交。归并和推送分别取得授权。归并前记录源提交，在接收工作树核对分支、HEAD 和状态，归并后复核两边的历史。必须原地切换时先备份本地改动，用 `git switch --no-overwrite-ignore`。

## 提交前执行 quant-iteration

任务开始时固定本轮的验收命令与文件范围。功能完成后、提交前运行验收。失败时查阅日志，在同一轮内修正并重试。通过后把验收结果与证据路径写入交接。阶段性 Checkpoint 选择能验证已完成部分的检查。

当前克隆使用共享 `pre-commit` 钩子，在普通 `git commit` 时自动运行原 agent-engineering 执行器的 `start → verify → finish`。钩子绑定工作树、分支、起点 HEAD 和暂存范围。检查失败、暂存越界、任务文件部分暂存或绑定过期都会阻止提交。验收输出和 `HANDOFF.md` 保存在用户目录的 `.banking-commit-runs` 下。命令行会打印本轮路径。

每个任务准备一个本地 JSON 清单，按实际模块填写。例如，修改 Python 算法时可将对应的单元测试作为验收命令。

```json
{
  "task_id": "cn-research",
  "goal": "验证 A 股研究回放",
  "allowed_paths": ["src/replay.py", "tests/test_replay.py"],
  "checks": [{"id": "replay", "criterion": "回放测试通过", "argv": ["{python}", "-m", "unittest", "discover", "-s", "tests", "-p", "test_replay.py"]}],
  "max_attempts": 4,
  "timeout_seconds": 120
}
```

在实际任务工作树执行以下 PowerShell 命令，将示例路径换成本任务清单。提交成功后，新一轮任务重新绑定当前 HEAD。

```powershell
$common = git rev-parse --path-format=absolute --git-common-dir
python -B "$common/hooks/banking-policy/gate.py" bind "C:/path/to/profile.json"
```

新克隆首次在 `main` 执行 `python tools/commit-policy/install.py`（Python 3.11+）。安装一次即覆盖该克隆内使用默认 hooks 目录的所有分支与链接工作树。更新执行器后重跑安装命令。Git 的本地钩子可由 `--no-verify` 跳过，远端强制检查需要另行配置。
