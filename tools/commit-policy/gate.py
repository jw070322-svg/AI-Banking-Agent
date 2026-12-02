"""Bind a task to one worktree and verify its staged files at commit time."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from run import Blocked, Run, atomic_write, encoded, fingerprint, git_env, identity, load_task, require


def git(*args, env=None):
    return subprocess.check_output(["git", *args], env=env)


def git_path(*args):
    return Path(os.fsdecode(git("rev-parse", "--path-format=absolute", *args)).strip()).resolve()


def task_pointer():
    return git_path("--absolute-git-dir") / "banking-commit-task"


def bind(profile):
    tree = git_path("--show-toplevel")
    common = git_path("--git-common-dir")
    task = json.loads(profile.read_text(encoding="utf-8-sig"))
    branch = git("branch", "--show-current").decode().strip()
    require(branch, "Select a named branch before binding a commit task")
    task.update(worktree=str(tree), git_common_dir=str(common), branch=branch,
                start_sha=git("rev-parse", "HEAD").decode().strip())
    evidence = Path.home() / ".banking-commit-runs"
    evidence.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="task-", dir=evidence))
    manifest = folder / "task.json"
    atomic_write(manifest, encoded(task))
    load_task(manifest)
    atomic_write(task_pointer(), str(manifest).encode("utf-8"))
    print("Task manifest:", manifest)


class CommitRun(Run):
    def snapshot(self):
        ident = identity(self.tree, self.task)
        require(git_path("--show-toplevel") == self.tree, "Task belongs to another worktree")
        diff = ("diff", "--cached", "--no-renames", "--raw", "--no-abbrev", "-z", "HEAD")
        require(git(*diff) == git(*diff, env=git_env()),
                "Stage the task files first and commit the reviewed index")
        paths = [os.fsdecode(p) for p in git("diff", "--cached", "--no-renames",
                                               "--name-only", "-z", "HEAD").split(b"\0") if p]
        allowed = self.task["allowed_paths"]
        outside = set(paths) - set(allowed)
        require(not outside, "Staged paths outside the task: " + ", ".join(sorted(outside)))
        require(paths, "No staged task changes")
        # Filter nul-delimited results here to avoid the Windows argument limit
        # and to treat filenames containing pathspec characters literally.
        allowed_set = set(allowed)
        local_diff = set(map(os.fsdecode, git("diff", "--name-only", "-z").split(b"\0")))
        require(not local_diff & allowed_set, "Review and stage outstanding changes to task files first")
        index = []
        indexed = set()
        for record in git("ls-files", "--stage", "-z").split(b"\0"):
            if record:
                name = os.fsdecode(record.split(b"\t", 1)[1])
                if name in allowed_set:
                    index.append(os.fsdecode(record))
                    indexed.add(name)
        git("diff", "--cached", "--check")
        files = {name: fingerprint(self.tree, name) for name in allowed}
        require(not any(value is not None and name not in indexed for name, value in files.items()),
                "Review untracked task files before verification")
        return {"identity": ident, "files": files, "index": index}, paths


def check():
    pointer = task_pointer()
    require(pointer.is_file(), "Bind a task profile first. See: git show main:AGENTS.md")
    manifest = Path(pointer.read_text(encoding="utf-8"))
    run = CommitRun(argparse.Namespace(task=manifest, run_dir=manifest.parent / "run",
                                       tool=None, purpose=None, arg=[]))
    require(run.tree == git_path("--show-toplevel"), "Bind a task for this worktree")
    identity(run.tree, run.task)
    if not run.state_path.exists():
        run.execute("start")
    run.execute("verify")
    run.execute("finish")
    print("Verified commit. Evidence:", run.folder / "HANDOFF.md")


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "bind":
            bind(Path(sys.argv[2]))
        elif len(sys.argv) == 1:
            check()
        else:
            raise Blocked("Usage: gate.py [bind PROFILE.json]")
    except (Blocked, ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Banking commit check: {exc}")
