"""Exercise real Git commits in an isolated clone with two linked worktrees."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


INSTALLER = Path(__file__).with_name("install.py").resolve()


class SharedHookTest(unittest.TestCase):
    def test_branch_and_worktree_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            tree = home / "main"
            tree.mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(HOME=tmp, USERPROFILE=tmp, GIT_CONFIG_NOSYSTEM="1")

            def run(*argv, cwd=tree, success=True):
                result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True)
                self.assertEqual(result.returncode == 0, success, result.stderr)
                return result.stderr.decode(errors="replace")

            run("git", "init", "-b", "main")
            run("git", "config", "user.name", "Test")
            run("git", "config", "user.email", "test@example.invalid")
            run("git", "commit", "--allow-empty", "-m", "initial")
            other = home / "feature"
            run("git", "worktree", "add", "-b", "feature", str(other))
            run(sys.executable, str(INSTALLER))
            gate = tree / ".git/hooks/banking-policy/gate.py"
            profile = home / "profile.json"
            profile.write_text(json.dumps({
                "task_id": "sample", "goal": "verify sample",
                "allowed_paths": ["sample", *[f"module/{'long-component-' * 6}{i}.py" for i in range(400)]],
                "checks": [{"id": "sample", "criterion": "expected file contents",
                            "argv": ["{python}", "-c", "from pathlib import Path; assert Path('sample').read_text() == 'ok'"]}],
                "max_attempts": 3, "timeout_seconds": 20,
            }), encoding="utf-8")
            for wt in (tree, other):
                sample = wt / "sample"
                sample.write_text("wrong")
                run("git", "add", "sample", cwd=wt)
                self.assertIn("Bind a task", run("git", "commit", "-m", "missing", cwd=wt, success=False))
                run(sys.executable, "-B", str(gate), "bind", str(profile), cwd=wt)
                run("git", "commit", "-m", "failed check", cwd=wt, success=False)
                sample.write_text("ok")
                run("git", "commit", "-m", "partially staged", cwd=wt, success=False)
                run("git", "add", "sample", cwd=wt)
                (wt / "unrelated").write_text("other task")
                run("git", "add", "unrelated", cwd=wt)
                run("git", "commit", "-m", "outside scope", cwd=wt, success=False)
                run("git", "restore", "--staged", "unrelated", cwd=wt)
                run("git", "commit", "-m", "valid", cwd=wt)
                run("git", "add", "unrelated", cwd=wt)
                self.assertIn("HEAD mismatch", run("git", "commit", "-m", "stale", cwd=wt, success=False))
            self.assertEqual(len(list(home.glob(".banking-commit-runs/*/run/HANDOFF.md"))), 2)


if __name__ == "__main__":
    unittest.main()
