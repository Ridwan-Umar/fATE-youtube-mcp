"""``local-check``: build, check, test and start the server, then report each step honestly.

    uv run --locked python scripts/local_check.py
    uv run --locked python scripts/local_check.py --report local-check-report.md
    uv run --locked python scripts/local_check.py --live-video-id <id>   # needs an API key
    uv run --locked python scripts/local_check.py --only live-personal --live-account main

Steps, in order. Each ends as PASS, FAIL or SKIPPED with a reason; nothing is assumed:

1. ``environment``     ``uv sync --locked`` (``--no-sync`` marks it SKIPPED)
2. ``build``           ``uv build`` into a temporary directory (the tree is not modified)
3. ``lint``            ``ruff check .``
4. ``format``          ``ruff format --check .``
5. ``tests``           ``pytest -q`` (offline; no credentials)
6. ``repository``      ``scripts/check_repository.py`` (secrets, skills, brain, ADRs)
7. ``examples``        every ``examples/*.py``
8. ``server``          start the real ``youtube-mcp`` entry point over stdio with an empty,
                       temporary data directory and credentials removed; initialise, list
                       tools, read ``youtube://guide`` and ``youtube://quota/status``; stop it
9. ``fixture-tool``    start ``scripts/fixture_server.py`` over stdio and call the read-only
                       ``get_video_summary`` tool on a synthetic video; stop it
10. ``live-tool``      only with ``--live-video-id`` and ``YOUTUBE_API_KEY``: start the real
                       server with your environment and call ``get_video_summary`` once
                       (costs about 1 quota unit). Otherwise SKIPPED, never PASS
11. ``live-personal``  only with ``--live-account`` and ``YOUTUBE_MCP_CLIENT_SECRETS``, after
                       ``youtube-mcp-auth login <account>``: start the real server for that
                       account and call ``analyse_engagement`` and ``recommend_videos`` once
                       each (a few dozen units and at most one search). The report keeps
                       counts and statuses only, never titles or IDs. Otherwise SKIPPED

Every server step closes standard input, waits for the process to exit, then terminates
and finally kills it. The step reports which happened and fails if the process survives.
The exit status is 1 if any step failed, else 0. SKIPPED steps are not failures, but they
are listed so that a report never implies a check that did not run.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_VERSION = "2025-11-25"
FIXTURE_VIDEO_ID = "fATEvid0001"
CREDENTIAL_VARIABLES = ("YOUTUBE_API_KEY", "YOUTUBE_MCP_CLIENT_SECRETS", "YOUTUBE_MCP_ACCOUNT")
STEP_TIMEOUT = 900
REPLY_TIMEOUT = 30
EXIT_GRACE = 10


@dataclass
class Step:
    name: str
    status: str  # PASS, FAIL or SKIPPED
    detail: str
    seconds: float = 0.0


class CheckFailed(Exception):
    """A step ran and its check did not hold."""


class Skipped(Exception):
    """A step's prerequisites are absent; it did not run."""


# Commands


def run_command(command: list[str], *, timeout: int = STEP_TIMEOUT) -> str:
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise CheckFailed(f"timed out after {timeout}s: {' '.join(command)}") from error
    except OSError as error:
        raise CheckFailed(f"could not run {command[0]}: {error}") from error
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        tail = "\n".join(output.splitlines()[-15:])
        raise CheckFailed(f"exit {result.returncode}: {' '.join(command)}\n{tail}")
    return output.splitlines()[-1] if output else "ok"


def uv() -> str:
    path = shutil.which("uv")
    if path is None:
        raise CheckFailed("uv is not installed or not on PATH; see docs/setup.md")
    return path


def in_env(*args: str) -> list[str]:
    return [uv(), "run", "--locked", *args]


# A minimal stdio MCP client that owns its process, so stopping it can be verified.


class StdioSession:
    def __init__(self, command: list[str], env: dict[str, str]) -> None:
        self.command = command
        self.process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._stderr: list[str] = []
        self._next_id = 0
        threading.Thread(target=self._pump, args=(self.process.stdout, True), daemon=True).start()
        threading.Thread(target=self._pump, args=(self.process.stderr, False), daemon=True).start()

    def _pump(self, stream, is_stdout: bool) -> None:
        for line in stream:
            (self._lines.put if is_stdout else self._stderr.append)(line)
        if is_stdout:
            self._lines.put(None)

    def request(self, method: str, params: dict | None = None) -> dict:
        self._next_id += 1
        message = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)
        deadline = time.monotonic() + REPLY_TIMEOUT
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CheckFailed(f"no reply to {method} within {REPLY_TIMEOUT}s")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                continue
            if line is None:
                raise CheckFailed(f"server closed standard output during {method}{self.stderr()}")
            try:
                reply = json.loads(line)
            except json.JSONDecodeError as error:
                # Standard output must carry protocol messages only (SRS 3.4).
                raise CheckFailed(
                    f"non-protocol output on standard output: {line[:120]!r}"
                ) from error
            if reply.get("id") != self._next_id:
                continue  # a notification or log message
            if "error" in reply:
                raise CheckFailed(f"{method} returned error {reply['error']}")
            return reply["result"]

    def notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method})

    def _send(self, message: dict) -> None:
        try:
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
        except OSError as error:
            raise CheckFailed(f"server is not accepting input{self.stderr()}") from error

    def initialise(self) -> dict:
        result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "local-check", "version": "1"},
            },
        )
        self.notify("notifications/initialized")
        return result

    def stop(self) -> str:
        """Close stdin, wait, then terminate, then kill. Raise if the process survives."""
        if self.process.poll() is not None:
            return f"process had already exited with code {self.process.returncode}"
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            code = self.process.wait(timeout=EXIT_GRACE)
            return f"process exited with code {code} after stdin closed"
        except subprocess.TimeoutExpired:
            pass
        self.process.terminate()
        try:
            self.process.wait(timeout=EXIT_GRACE)
            return "process did not exit on stdin close; terminated"
        except subprocess.TimeoutExpired:
            pass
        self.process.kill()
        try:
            self.process.wait(timeout=EXIT_GRACE)
        except subprocess.TimeoutExpired as error:
            raise CheckFailed(f"process {self.process.pid} could not be stopped") from error
        return "process ignored stdin close and terminate; killed"

    def stderr(self) -> str:
        text = "".join(self._stderr).strip()
        return f"\nserver stderr: {text[-500:]}" if text else ""


def server_command(*, fixture: bool) -> list[str]:
    if fixture:
        return [sys.executable, str(ROOT / "scripts" / "fixture_server.py")]
    scripts = Path(sys.executable).parent
    for name in ("youtube-mcp.exe", "youtube-mcp"):
        if (scripts / name).is_file():
            return [str(scripts / name)]
    return [sys.executable, "-m", "youtube_mcp.server"]


def offline_env(data_dir: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in CREDENTIAL_VARIABLES}
    env["YOUTUBE_MCP_DATA_DIR"] = data_dir
    return env


def with_session(command: list[str], env: dict[str, str], work: Callable[[StdioSession], str]):
    session = StdioSession(command, env)
    outcome: str | None = None
    try:
        outcome = work(session)
    finally:
        stopped = session.stop()
    return f"{outcome}; {stopped}"


def call_summary(session: StdioSession, video_id: str) -> dict:
    tools = {tool["name"] for tool in session.request("tools/list")["tools"]}
    if "get_video_summary" not in tools:
        raise CheckFailed(f"get_video_summary is not registered; tools: {sorted(tools)}")
    result = session.request(
        "tools/call", {"name": "get_video_summary", "arguments": {"reference": video_id}}
    )
    body = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    if result.get("isError"):
        error = body.get("error", {})
        raise CheckFailed(
            f"get_video_summary failed: {error.get('category')}: {error.get('message')}"
        )
    return body


PERSONAL_TOOLS = ("analyse_engagement", "recommend_videos")


def call_personal(session: StdioSession, name: str, arguments: dict) -> str:
    """Call one personal tool and describe the result with counts only (no account data)."""
    result = session.request("tools/call", {"name": name, "arguments": arguments})
    body = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    if result.get("isError") or body.get("error"):
        error = body.get("error") or {}
        raise CheckFailed(f"{name} failed: {error.get('category')}: {error.get('message')}")
    # recommend_videos nests its ranking under "recommendations".
    ranking = body.get("recommendations") if isinstance(body.get("recommendations"), dict) else body
    coverage = body.get("coverage") or ranking.get("source_coverage") or {}
    counts = coverage.get("source_counts")
    parts = [f"status={body.get('status', 'n/a')}"]
    if body.get("topic_origin"):
        parts.append(f"topic_origin={body['topic_origin']}")
    if counts is not None:
        parts.append("sources=" + ",".join(f"{k}:{v}" for k, v in sorted(counts.items())))
    if coverage.get("truncated_sources"):
        parts.append("truncated=" + ",".join(sorted(coverage["truncated_sources"])))
    if "unique_video_count" in body:
        parts.append(f"unique_videos={body['unique_video_count']}")
    if "items" in ranking:
        parts.append(f"recommendations={len(ranking['items'])}")
    return f"{name} " + " ".join(parts)


# Steps


def step_environment(args) -> str:
    if args.no_sync:
        raise Skipped("--no-sync given; using the current environment")
    return run_command([uv(), "sync", "--locked"])


def step_build(args) -> str:
    with tempfile.TemporaryDirectory() as out:
        run_command([uv(), "build", "--out-dir", out])
        built = sorted(p.name for p in Path(out).iterdir())
    if not any(n.endswith(".whl") for n in built) or not any(n.endswith(".tar.gz") for n in built):
        raise CheckFailed(f"expected a wheel and a source distribution, got {built}")
    return ", ".join(built)


def step_lint(args) -> str:
    return run_command(in_env("ruff", "check", "."))


def step_format(args) -> str:
    return run_command(in_env("ruff", "format", "--check", "."))


def step_tests(args) -> str:
    return run_command(in_env("pytest", "-q", "-p", "no:cacheprovider"))


def step_repository(args) -> str:
    try:
        result = subprocess.run(
            in_env("python", "scripts/check_repository.py"),
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=STEP_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CheckFailed(f"repository checks did not run: {error}") from error
    lines = result.stdout.splitlines()
    totals = [line.split(None, 1)[1] for line in lines if line.startswith(("PASS", "FAIL"))]
    summary = "; ".join(totals)
    if result.returncode != 0:
        errors = "\n".join(line for line in lines if line.startswith("ERROR"))
        raise CheckFailed(f"{summary}\n{errors}")
    return summary


def step_examples(args) -> str:
    examples = sorted((ROOT / "examples").glob("*.py"))
    if not examples:
        raise Skipped("no examples found")
    for example in examples:
        run_command(in_env("python", str(example.relative_to(ROOT))))
    return f"{len(examples)} examples ran"


def step_server(args) -> str:
    def work(session: StdioSession) -> str:
        info = session.initialise()["serverInfo"]
        tools = session.request("tools/list")["tools"]
        guide = session.request("resources/read", {"uri": "youtube://guide"})
        quota = session.request("resources/read", {"uri": "youtube://quota/status"})
        if "metadata only" not in guide["contents"][0]["text"]:
            raise CheckFailed("youtube://guide did not return the usage guidance")
        units = json.loads(quota["contents"][0]["text"])["units"]
        return (
            f"{info['name']} {info['version']} started; {len(tools)} tools without "
            f"credentials; guide read; quota {units['available_units']}/"
            f"{units['budget_units']} units available"
        )

    with tempfile.TemporaryDirectory() as data_dir:
        return with_session(server_command(fixture=False), offline_env(data_dir), work)


def step_fixture_tool(args) -> str:
    def work(session: StdioSession) -> str:
        session.initialise()
        body = call_summary(session, FIXTURE_VIDEO_ID)
        if body.get("video", {}).get("id") != FIXTURE_VIDEO_ID:
            raise CheckFailed(f"unexpected summary body: {str(body)[:200]}")
        return f"get_video_summary({FIXTURE_VIDEO_ID}) returned a metadata summary (fixture data)"

    with tempfile.TemporaryDirectory() as data_dir:
        return with_session(server_command(fixture=True), offline_env(data_dir), work)


def step_live_tool(args) -> str:
    if not args.live_video_id:
        raise Skipped("no --live-video-id given; live YouTube behaviour not checked")
    if not os.environ.get("YOUTUBE_API_KEY"):
        raise Skipped("YOUTUBE_API_KEY is not set; live YouTube behaviour not checked")

    def work(session: StdioSession) -> str:
        session.initialise()
        body = call_summary(session, args.live_video_id)
        return f"live get_video_summary returned video {body.get('video', {}).get('id')}"

    return with_session(server_command(fixture=False), dict(os.environ), work)


def step_live_personal(args) -> str:
    account = getattr(args, "live_account", None)
    if not account:
        raise Skipped("no --live-account given; live OAuth behaviour not checked")
    if not os.environ.get("YOUTUBE_MCP_CLIENT_SECRETS"):
        raise Skipped("YOUTUBE_MCP_CLIENT_SECRETS is not set; live OAuth behaviour not checked")

    def work(session: StdioSession) -> str:
        session.initialise()
        tools = {tool["name"] for tool in session.request("tools/list")["tools"]}
        missing = [name for name in PERSONAL_TOOLS if name not in tools]
        if missing:
            raise CheckFailed(f"personal tools not registered: {missing}")
        return "; ".join(
            [
                call_personal(session, "analyse_engagement", {}),
                call_personal(session, "recommend_videos", {"limit": 5, "max_candidates": 25}),
            ]
        )

    env = {**os.environ, "YOUTUBE_MCP_ACCOUNT": account}
    return with_session(server_command(fixture=False), env, work)


STEPS: list[tuple[str, Callable]] = [
    ("environment", step_environment),
    ("build", step_build),
    ("lint", step_lint),
    ("format", step_format),
    ("tests", step_tests),
    ("repository", step_repository),
    ("examples", step_examples),
    ("server", step_server),
    ("fixture-tool", step_fixture_tool),
    ("live-tool", step_live_tool),
    ("live-personal", step_live_personal),
]


def run_steps(args, steps: list[tuple[str, Callable]] | None = None) -> list[Step]:
    results: list[Step] = []
    for name, function in STEPS if steps is None else steps:
        if args.only and name not in args.only:
            results.append(Step(name, "SKIPPED", "not selected with --only"))
            continue
        if results and results[0].name == "environment" and results[0].status == "FAIL":
            results.append(Step(name, "SKIPPED", "environment setup failed"))
            continue
        started = time.monotonic()
        try:
            status, detail = "PASS", function(args)
        except Skipped as reason:
            status, detail = "SKIPPED", str(reason)
        except CheckFailed as failure:
            status, detail = "FAIL", str(failure)
        except Exception as error:  # an unexpected crash is a failure, never a pass
            status, detail = "FAIL", f"{type(error).__name__}: {error}"
        results.append(Step(name, status, detail, time.monotonic() - started))
        print(f"{status:7} {name:13} {detail.splitlines()[0] if detail else ''}", flush=True)
    return results


def render(results: list[Step]) -> str:
    counts = {s: sum(r.status == s for r in results) for s in ("PASS", "FAIL", "SKIPPED")}
    lines = [
        "# local-check report",
        "",
        f"- Run at: {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"- Commit: {_commit()}",
        f"- Platform: {platform.platform()}; Python {platform.python_version()}",
        f"- Result: {counts['PASS']} passed, {counts['FAIL']} failed, {counts['SKIPPED']} skipped",
        "",
        "| Step | Status | Seconds | Detail |",
        "|---|---|---|---|",
    ]
    for r in results:
        detail = r.detail.replace("|", "\\|").replace("\n", "<br>")
        lines.append(f"| {r.name} | {r.status} | {r.seconds:.1f} | {detail} |")
    lines += [
        "",
        "Fixture steps use synthetic data. A SKIPPED live step means live YouTube behaviour",
        "was not checked by this run. Live personal details are counts only.",
    ]
    return "\n".join(lines) + "\n"


def _commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        return result.stdout.strip() + (" (uncommitted changes)" if dirty else "")
    except OSError:
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the project's local checks.")
    parser.add_argument("--no-sync", action="store_true", help="skip uv sync --locked")
    parser.add_argument("--only", nargs="+", choices=[n for n, _ in STEPS], help="run these")
    parser.add_argument("--live-video-id", help="video ID for the optional live tool call")
    parser.add_argument("--live-account", help="authorised account for the live personal step")
    parser.add_argument("--report", type=Path, help="also write a Markdown report here")
    args = parser.parse_args(argv)
    results = run_steps(args)
    report = render(results)
    if args.report:
        args.report.write_text(report, encoding="utf-8")
        print(f"Report written to {args.report}")
    failed = [r.name for r in results if r.status == "FAIL"]
    skipped = [r.name for r in results if r.status == "SKIPPED"]
    print(
        f"local-check: {'FAIL' if failed else 'PASS'}"
        + (f"; failed: {', '.join(failed)}" if failed else "")
        + (f"; skipped: {', '.join(skipped)}" if skipped else "")
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
