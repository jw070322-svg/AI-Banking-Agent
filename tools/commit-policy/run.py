"""Gate a local agent's acceptance checks and produce a reproducible handoff."""

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import subprocess
import sys
import tempfile
import time


VERSION = "1.1"
TASK_KEYS = {"task_id", "goal", "worktree", "git_common_dir", "branch",
             "start_sha", "allowed_paths", "checks", "max_attempts", "timeout_seconds"}
TOOL_KEYS = {"id", "stage", "purpose_hint", "kind", "argv", "inputs",
             "timeout_seconds", "criterion"}
TOOL_STAGES = {"implement"}
TOOL_KINDS = {"observational"}
TOOL_ID = re.compile(r"[A-Za-z0-9._-]+")
TOOL_INPUT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class Blocked(Exception):
    pass


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def encoded(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        finally:
            stream.close()
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def unique_keys(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise Blocked(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def require(condition, message):
    if not condition:
        raise Blocked(message)


def string(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def safe_relative(name):
    require(string(name) and "\\" not in name and ":" not in name,
            f"expected a relative file path with forward slashes: {name!r}")
    parts = name.split("/")
    require(all(part and part not in (".", "..") and part.casefold() != ".git"
                and part == part.rstrip(" .") and not PureWindowsPath(part).is_reserved()
                for part in parts), f"invalid file path: {name!r}")


def validate_tools(tools):
    require(isinstance(tools, list) and tools, "tools must be a non-empty list when present")
    ids = set()
    for tool in tools:
        require(isinstance(tool, dict) and set(tool) == TOOL_KEYS,
                "tool fields must be " + ", ".join(sorted(TOOL_KEYS)))
        require(isinstance(tool["id"], str) and TOOL_ID.fullmatch(tool["id"])
                and tool["id"] not in ids, "missing, unsafe or duplicate tool id")
        ids.add(tool["id"])
        require(tool["stage"] in TOOL_STAGES, f"unsupported tool stage: {tool['stage']!r}")
        require(tool["kind"] in TOOL_KINDS, f"unsupported tool kind: {tool['kind']!r}")
        require(string(tool["purpose_hint"]) and string(tool["criterion"]),
                "tool purpose_hint and criterion are required")
        argv = tool["argv"]
        require(isinstance(argv, list) and argv and string(argv[0]) and
                all(isinstance(a, str) and "\x00" not in a for a in argv), "invalid tool argv")
        inputs = tool["inputs"]
        require(isinstance(inputs, dict), "tool inputs must be an object")
        for name, kind in inputs.items():
            require(isinstance(name, str) and TOOL_INPUT_NAME.fullmatch(name),
                    f"invalid tool input name: {name!r}")
            require(kind == "string", f"unsupported tool input type: {kind!r}")
        require("python" not in inputs, "'python' is a reserved input name")
        placeholders = set()
        for element in argv:
            placeholders.update(PLACEHOLDER.findall(element))
        require(placeholders - {"python"} == set(inputs),
                "tool argv placeholders must match declared inputs")
        require(type(tool["timeout_seconds"]) is int and tool["timeout_seconds"] > 0,
                "tool timeout_seconds must be a positive integer")


def load_task(path):
    raw = path.read_bytes()
    task = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    require(isinstance(task, dict) and TASK_KEYS <= set(task) <= TASK_KEYS | {"tools"},
            "task fields do not match v1")
    if "tools" in task:
        validate_tools(task["tools"])
    for key in ("task_id", "goal", "worktree", "git_common_dir", "branch", "start_sha"):
        require(string(task[key]), f"missing {key}")
    require(re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", task["start_sha"]),
            "start_sha must contain the full commit hash")
    for key in ("worktree", "git_common_dir"):
        require(Path(task[key]).is_absolute(), f"{key} must be absolute")
    for key in ("max_attempts", "timeout_seconds"):
        require(type(task[key]) is int and task[key] > 0, f"{key} must be a positive integer")
    paths = task["allowed_paths"]
    require(isinstance(paths, list) and paths, "allowed_paths must list exact file paths")
    for name in paths:
        safe_relative(name)
    require(len(set(paths)) == len(paths), "duplicate allowed path")
    checks = task["checks"]
    require(isinstance(checks, list) and checks, "at least one acceptance check is required")
    ids = set()
    for check in checks:
        require(isinstance(check, dict) and set(check) == {"id", "criterion", "argv"},
                "check fields must be id, criterion and argv")
        require(string(check["id"]) and check["id"] not in ids, "missing or duplicate check id")
        require(string(check["criterion"]), "missing check criterion")
        argv = check["argv"]
        require(isinstance(argv, list) and argv and string(argv[0]) and
                all(isinstance(a, str) and "\x00" not in a for a in argv), "invalid argv")
        ids.add(check["id"])
    return task, digest(raw)


def git_env():
    # Explicit cwd is only authoritative when caller-side Git routing is absent.
    env = os.environ.copy()
    for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                 "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE"):
        env.pop(name, None)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def git(tree, *args):
    result = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(tree), *args],
                            env=git_env(), capture_output=True, timeout=120, cwd=tree)
    if result.returncode:
        raise Blocked("git " + args[0] + ": " + result.stderr.decode(errors="replace").strip())
    return result.stdout


def identity(tree, task):
    def query(*args):
        return os.fsdecode(git(tree, *args)).rstrip("\r\n")
    root = Path(query("rev-parse", "--show-toplevel")).resolve()
    common = Path(query("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
    branch = query("branch", "--show-current")
    head = query("rev-parse", "--verify", "HEAD")
    registry = git(tree, "worktree", "list", "--porcelain", "-z").split(b"\0")
    registered = {Path(os.fsdecode(s[9:])).resolve() for s in registry if s.startswith(b"worktree ")}
    require(root == tree and tree in registered, "wrong or unregistered worktree")
    require(common == Path(task["git_common_dir"]).resolve(), "unexpected common Git directory")
    require(branch == task["branch"], f"branch mismatch: {branch!r}")
    require(head == task["start_sha"].lower(), f"HEAD mismatch: {head}")
    return {"worktree": str(tree), "git_common_dir": str(common), "branch": branch, "head": head}


def fingerprint(tree, name):
    path = tree.joinpath(*PurePosixPath(name).parts)
    require(path.parent.resolve().is_relative_to(tree), f"path crosses worktree boundary: {name}")
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        return ["link", os.readlink(path)]
    require(stat.S_ISREG(mode), f"cannot fingerprint directory, special file or submodule: {name}")
    return ["file", stat.S_IMODE(mode), file_hash(path)]


def snapshot(tree, task):
    ident = identity(tree, task)
    statuses = {}
    raw = git(tree, "status", "--porcelain=v1", "-z", "--no-renames",
              "--untracked-files=all", "--ignore-submodules=none")
    for record in raw.split(b"\0"):
        if record:
            statuses[os.fsdecode(record[3:])] = record[:2].decode("ascii")
    names = sorted(set(statuses) | set(task["allowed_paths"]))
    index = {}
    for record in git(tree, "ls-files", "--stage", "-z").split(b"\0"):
        if record:
            entry, file = record.split(b"\t", 1)
            name = os.fsdecode(file)
            if name in statuses or name in task["allowed_paths"]:
                index.setdefault(name, []).append(entry.decode("ascii"))
    entries = {name: {"status": statuses.get(name, "  "), "index": index.get(name, []),
                      "working": fingerprint(tree, name)} for name in names}
    for name in task["allowed_paths"]:
        require(not (tree / name).is_symlink() and (tree / name).resolve() == tree / name,
                f"allowed path crosses a link: {name}")
    return {"identity": ident, "files": entries}, statuses


def scope(current, baseline, allowed):
    old = baseline["files"]
    new = current["files"]
    outside = [n for n in sorted(old.keys() | new.keys()) if n not in allowed and old.get(n) != new.get(n)]
    require(not outside, "out-of-scope change: " + ", ".join(outside[:10]))


@contextlib.contextmanager
def run_lock(folder):
    with (folder / ".lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            acquire = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            release = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            release = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        try:
            acquire()
        except OSError as exc:
            raise Blocked("another invocation is using this run directory") from exc
        try:
            yield
        finally:
            lock.seek(0)
            release()


class Run:
    def __init__(self, args):
        self.task_path = args.task.resolve()
        self.task, self.task_hash = load_task(self.task_path)
        self.tree = Path(self.task["worktree"]).resolve(strict=True)
        require(args.run_dir.is_absolute(), "run-dir must be absolute")
        self.folder = args.run_dir.resolve()
        for protected in (self.tree, Path(self.task["git_common_dir"]).resolve()):
            require(not self.folder.is_relative_to(protected) and not protected.is_relative_to(self.folder),
                    "run-dir must be separate from the worktree and Git directory")
        self.state_path = self.folder / "state.json"
        self.state = {}
        self.tool_id = args.tool
        self.purpose = args.purpose
        self.raw_args = args.arg

    def save(self, stage):
        self.state["state"] = stage
        self.state["updated"] = now()
        atomic_write(self.state_path, encoded(self.state))

    def event(self, kind, **fields):
        record = dict(timestamp=now(), event=kind, task_id=self.task["task_id"], **fields)
        with (self.folder / "events.jsonl").open("ab") as stream:
            stream.write(json.dumps(record, ensure_ascii=True).encode() + b"\n")
            stream.flush()
            os.fsync(stream.fileno())

    def evidence(self, path):
        return {"path": path.name, "sha256": file_hash(path)}

    def checked(self, ref):
        name = ref["path"]
        require(isinstance(name, str) and Path(name).name == name, "invalid evidence path")
        path = self.folder / name
        require(path.is_file() and path.resolve() == path and file_hash(path) == ref["sha256"],
                f"missing or altered evidence: {name}")
        return path

    def snapshot(self):
        return snapshot(self.tree, self.task)

    def start(self):
        require(all(p.name == ".lock" for p in self.folder.iterdir()),
                "initial run-dir must be empty")
        snap, statuses = self.snapshot()
        baseline = self.folder / "baseline.json"
        atomic_write(baseline, encoded(snap))
        self.state = {"version": VERSION, "runner_sha256": file_hash(Path(__file__)),
                      "task_id": self.task["task_id"], "task_sha256": self.task_hash,
                      "baseline": self.evidence(baseline), "attempts": 0,
                      "started": now(), "checks": [], "usage": {"tokens": None, "cost": None}}
        self.event("start", identity=snap["identity"], existing_changes=statuses)
        self.save("started")

    def read_state(self):
        require(self.state_path.is_file(), "run has not started")
        self.state = json.loads(self.state_path.read_bytes())
        require(self.state["task_sha256"] == self.task_hash, "manifest changed after start")
        require(self.state["runner_sha256"] == file_hash(Path(__file__)), "runner changed after start")
        self.checked(self.state["baseline"])
        if self.state["state"] == "verifying":
            self.state["reason"] = "previous verification interrupted; attempt charged, inspect outputs before retry"
            self.event("interrupted", attempt=self.state["attempts"])
            self.save("blocked")

    def scoped_snapshot(self):
        current, statuses = self.snapshot()
        baseline = json.loads(self.checked(self.state["baseline"]).read_bytes())
        scope(current, baseline, set(self.task["allowed_paths"]))
        return current, statuses

    def proof(self, version):
        require(self.state["state"] in ("verified", "complete"), "successful verify required before finish")
        require(version == self.state["content_sha256"], "working tree changed; rerun verify")
        results = self.state["checks"]
        require([r["id"] for r in results] == [c["id"] for c in self.task["checks"]],
                "missing acceptance results")
        for result in results:
            require(result["returncode"] == 0, "acceptance check did not pass")
            self.checked(result["output"])
        for record in self.state.get("tools_used", []):
            require(record.get("returncode") is not None, "tool invocation has no recorded result")
            self.checked(record["output"])
        self.checked(self.state["verified_snapshot"])
        if self.state["state"] == "complete":
            self.checked(self.state["handoff"])

    def check(self, check, index, version):
        attempt = self.state["attempts"]
        argv = list(check["argv"])
        if argv[0] == "{python}":
            argv[0] = sys.executable
        raw = self.folder / f"attempt-{attempt:03d}-check-{index:03d}.log"
        started = time.monotonic()
        tool = dict(id=check["id"], criterion=check["criterion"], attempt=attempt,
                    argv=argv, cwd=str(self.tree), content_sha256=version, started=now())
        self.event("check_start", **tool)
        with raw.open("xb") as output:
            try:
                result = subprocess.run(argv, cwd=self.tree, shell=False, env=git_env(),
                                        stdin=subprocess.DEVNULL, stdout=output,
                                        stderr=subprocess.STDOUT, timeout=self.task["timeout_seconds"])
                code, error = result.returncode, None
            except (OSError, subprocess.TimeoutExpired) as exc:
                code, error = None, str(exc)
            output.flush()
            os.fsync(output.fileno())
        tool.update(returncode=code, error=error, output=self.evidence(raw),
                    duration_ms=round((time.monotonic() - started) * 1000))
        self.state["checks"].append(tool)
        self.event("check_result", **tool)
        self.save("verifying")
        require(code == 0, f"check {check['id']} failed: {error or code}; see {raw.name}")

    def tool(self):
        state = self.state["state"]
        require(state in ("started", "blocked"),
                f"tool invocation requires started or blocked, not {state!r}")
        require(string(self.purpose), "purpose is required")
        declaration = next((t for t in self.task.get("tools") or []
                            if t["id"] == self.tool_id), None)
        require(declaration is not None, f"tool not declared: {self.tool_id}")
        params = {}
        for raw in self.raw_args:
            name, sep, value = raw.partition("=")
            require(sep and string(name) and string(value), f"invalid --arg: {raw!r}")
            require(name not in params, f"duplicate --arg: {name!r}")
            params[name] = value
        declared = declaration["inputs"]
        require(set(params) == set(declared),
                "arguments must be exactly: " + ", ".join(sorted(declared)))
        argv = [element.replace("{python}", sys.executable) for element in declaration["argv"]]
        argv = [PLACEHOLDER.sub(lambda match: params[match.group(1)], element)
                for element in argv]
        tools_used = self.state.setdefault("tools_used", [])
        seq = len(tools_used) + 1
        while (self.folder / f"tool-{seq:03d}-{self.tool_id}.log").exists():
            seq += 1
        raw = self.folder / f"tool-{seq:03d}-{self.tool_id}.log"
        started = time.monotonic()
        record = {"seq": seq, "tool_id": self.tool_id, "stage": declaration["stage"],
                  "kind": declaration["kind"], "purpose": self.purpose, "argv": argv,
                  "params": params, "cwd": str(self.tree), "started": now(),
                  "returncode": None, "error": None}
        self.event("tool_start", **{k: v for k, v in record.items() if k != "kind"})
        with raw.open("xb") as output:
            try:
                result = subprocess.run(argv, cwd=self.tree, shell=False, env=git_env(),
                                        stdin=subprocess.DEVNULL, stdout=output,
                                        stderr=subprocess.STDOUT,
                                        timeout=declaration["timeout_seconds"])
                code, error = result.returncode, None
            except (OSError, subprocess.TimeoutExpired) as exc:
                code, error = None, str(exc)
            output.flush()
            os.fsync(output.fileno())
        record.update(returncode=code, error=error, output=self.evidence(raw),
                      duration_ms=round((time.monotonic() - started) * 1000))
        tools_used.append(record)
        self.event("tool_result", **{k: v for k, v in record.items() if k != "kind"})
        self.save(state)
        return {"state": state, "task_id": self.task["task_id"], "tool_id": self.tool_id,
                "seq": seq, "returncode": code, "output": record["output"]["path"]}

    def verify(self, current):
        version = digest(encoded(current))
        if self.state["state"] in ("verified", "complete"):
            try:
                self.proof(version)
                return
            except Blocked as exc:
                self.event("invalidate", reason=str(exc))
        require(self.state["attempts"] < self.task["max_attempts"], "verification attempt budget exhausted")
        self.state["attempts"] += 1
        self.state["checks"] = []
        self.state.pop("reason", None)
        self.save("verifying")
        for i, check in enumerate(self.task["checks"], 1):
            self.check(check, i, version)
        after, _ = self.scoped_snapshot()
        require(current == after, "working tree changed during verification; inspect and rerun")
        validated = self.folder / f"attempt-{self.state['attempts']:03d}-snapshot.json"
        atomic_write(validated, encoded(after))
        self.state["verified_snapshot"] = self.evidence(validated)
        self.state["content_sha256"] = version
        self.event("verified", content_sha256=version, snapshot=self.state["verified_snapshot"])
        self.save("verified")

    def finish(self, current, statuses):
        self.proof(digest(encoded(current)))
        if self.state["state"] == "complete":
            return
        task = self.task
        handoff = self.folder / "HANDOFF.md"
        quoted = str(self.tree).replace("'", "''")
        lines = [
            "# Local agent handoff", "", task["goal"], "",
            f"- Task: {task['task_id']}", f"- Worktree: {self.tree}",
            f"- Shared Git directory: {current['identity']['git_common_dir']}",
            f"- Branch: {task['branch']}", f"- HEAD: {current['identity']['head']}",
            f"- Content SHA-256: {self.state['content_sha256']}",
            "- Allowed files: " + ", ".join(task["allowed_paths"]),
            "- Completed: all manifest acceptance checks passed.",
            "- Next: inspect the recorded changes and decide on version control actions.",
            "- Manifest: " + str(self.task_path), "", "## Resume", "", "```powershell",
            f"Set-Location -LiteralPath '{quoted}'", "Get-Location", "git rev-parse --show-toplevel",
            "git rev-parse --path-format=absolute --git-common-dir", "git branch --show-current",
            "git rev-parse HEAD", "git status --short --branch --untracked-files=all",
            "git diff --cached --name-status", "git diff --name-status", "```", "",
            "## Results", ""]
        for result in self.state["checks"]:
            output = result["output"]
            lines.append(f"- {result['id']} — {result['criterion']} (exit 0, [{output['path']}]({output['path']}), SHA-256 {output['sha256']})")
        lines.extend(["", "## Git status at verification", "", "```json",
                      json.dumps(statuses, ensure_ascii=False, indent=2), "```", "",
                      "See baseline.json for pre-existing changes and events.jsonl for tool arguments.", ""])
        atomic_write(handoff, "\n".join(lines).encode("utf-8"))
        self.state["handoff"] = self.evidence(handoff)
        self.event("finish", handoff=self.state["handoff"])
        self.save("complete")

    def execute(self, action):
        if action == "start":
            self.folder.mkdir(parents=True, exist_ok=True)
        require(self.folder.is_dir(), "run directory does not exist")
        with run_lock(self.folder):
            if action == "start" and not self.state_path.exists():
                self.start()
            else:
                self.read_state()
                if action == "tool":
                    try:
                        return self.tool()
                    except (Blocked, OSError, subprocess.SubprocessError) as exc:
                        self.event("tool_blocked", reason=str(exc))
                        raise
                if action != "status":
                    try:
                        current, statuses = self.scoped_snapshot()
                        if action == "verify":
                            self.verify(current)
                        elif action == "finish":
                            self.finish(current, statuses)
                        elif self.state["state"] in ("verified", "complete"):
                            self.proof(digest(encoded(current)))
                    except (Blocked, OSError, subprocess.SubprocessError) as exc:
                        self.state["reason"] = str(exc)
                        self.event("blocked", action=action, reason=str(exc))
                        self.save("blocked")
                        raise
            return {"state": self.state["state"], "task_id": self.task["task_id"],
                    "attempts": self.state["attempts"],
                    "tools_used": len(self.state.get("tools_used", [])),
                    "run_dir": str(self.folder), "reason": self.state.get("reason")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "verify", "finish", "status", "tool"))
    parser.add_argument("--task", required=True, type=Path)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--tool", default=None)
    parser.add_argument("--purpose", default=None)
    parser.add_argument("--arg", action="append", default=[], metavar="NAME=VALUE")
    args = parser.parse_args()
    if args.action == "tool" and (not args.tool or not args.purpose):
        parser.error("--tool and --purpose are required for the tool action")
    try:
        result = Run(args).execute(args.action)
    except (Blocked, ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"state": "blocked", "reason": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
