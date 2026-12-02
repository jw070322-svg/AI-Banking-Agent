"""Install the versioned commit check in this clone's shared default hooks directory."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys


def install():
    if subprocess.run(["git", "config", "--get", "core.hooksPath"],
                      stdout=subprocess.DEVNULL).returncode != 1:
        sys.exit("Existing core.hooksPath configuration: review it before installing")
    common = subprocess.check_output(["git", "rev-parse", "--path-format=absolute",
                                      "--git-common-dir"], text=True).strip()
    hooks = Path(common) / "hooks"
    hooks.mkdir(exist_ok=True)
    hook = hooks / "pre-commit"
    marker = "# AI Banking managed pre-commit v1"
    if hook.exists() and marker not in hook.read_text(encoding="utf-8").splitlines()[:2]:
        sys.exit("Existing pre-commit hook: integrate it before installing")
    package = hooks / "banking-policy"
    package.mkdir(exist_ok=True)
    for name in ("run.py", "gate.py"):
        temp = package / (name + ".new")
        shutil.copyfile(Path(__file__).with_name(name), temp)
        os.replace(temp, package / name)
    python = shlex.quote(Path(sys.executable).resolve().as_posix())
    temp = hooks / "banking-pre-commit.new"
    temp.write_bytes((f'#!/bin/sh\n{marker}\nexec {python} -B "$(dirname "$0")/banking-policy/gate.py"\n').encode())
    temp.chmod(0o755)
    os.replace(temp, hook)
    print("Installed:", hook)


if __name__ == "__main__":
    install()
