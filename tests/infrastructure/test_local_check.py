"""local-check reporting: PASS/FAIL/SKIPPED stay accurate and server processes are stopped.

The full local-check (build, tests, examples) is not run here; it would re-run this suite.
These tests exercise the reporting logic and the stdio process handling directly.
"""

import argparse
import importlib.util
import os
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "local_check.py"
_spec = importlib.util.spec_from_file_location("local_check", SCRIPT)
local_check = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = local_check
_spec.loader.exec_module(local_check)


def args(**overrides):
    values = {
        "no_sync": True,
        "only": None,
        "live_video_id": None,
        "live_account": None,
        "report": None,
    }
    return argparse.Namespace(**{**values, **overrides})


def passes(_):
    return "ok"


def fails(_):
    raise local_check.CheckFailed("ruff found 2 errors")


def skips(_):
    raise local_check.Skipped("no credentials")


def crashes(_):
    raise RuntimeError("boom")


def test_each_outcome_is_reported_as_it_happened(capsys):
    steps = [("a", passes), ("b", fails), ("c", skips), ("d", crashes)]
    results = local_check.run_steps(args(), steps)
    assert [(r.name, r.status) for r in results] == [
        ("a", "PASS"),
        ("b", "FAIL"),
        ("c", "SKIPPED"),
        ("d", "FAIL"),
    ]
    assert "RuntimeError: boom" in results[3].detail


def test_failed_environment_skips_everything_after_it():
    steps = [("environment", fails), ("tests", passes)]
    results = local_check.run_steps(args(), steps)
    assert results[1].status == "SKIPPED" and "environment" in results[1].detail


def test_only_marks_unselected_steps_skipped_not_passed():
    results = local_check.run_steps(args(only=["b"]), [("a", passes), ("b", passes)])
    assert [r.status for r in results] == ["SKIPPED", "PASS"]


def test_report_counts_and_escapes_details():
    results = [
        local_check.Step("a", "PASS", "x | y"),
        local_check.Step("b", "SKIPPED", "line1\nline2"),
    ]
    report = local_check.render(results)
    assert "1 passed, 0 failed, 1 skipped" in report
    assert "x \\| y" in report and "line1<br>line2" in report


def test_main_exit_status_follows_failures(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(local_check, "STEPS", [("a", passes), ("b", skips)])
    report = tmp_path / "report.md"
    assert local_check.main(["--no-sync", "--report", str(report)]) == 0
    assert "skipped: b" in capsys.readouterr().out
    assert "| b | SKIPPED |" in report.read_text(encoding="utf-8")
    monkeypatch.setattr(local_check, "STEPS", [("a", fails)])
    assert local_check.main(["--no-sync"]) == 1


def test_live_step_is_skipped_without_video_id_or_key(monkeypatch):
    with pytest.raises(local_check.Skipped):
        local_check.step_live_tool(args())
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    with pytest.raises(local_check.Skipped):
        local_check.step_live_tool(args(live_video_id="abc"))


def python(code):
    return [sys.executable, "-c", code]


def test_stop_reports_a_clean_exit_on_stdin_close():
    session = local_check.StdioSession(python("import sys; sys.stdin.read()"), dict(os.environ))
    assert "exited with code 0 after stdin closed" in session.stop()
    assert session.process.poll() == 0


def test_stop_escalates_when_the_process_ignores_stdin(monkeypatch):
    monkeypatch.setattr(local_check, "EXIT_GRACE", 1)
    session = local_check.StdioSession(python("import time; time.sleep(60)"), dict(os.environ))
    outcome = session.stop()
    assert "terminated" in outcome or "killed" in outcome
    assert session.process.poll() is not None


def test_non_protocol_stdout_fails_the_check():
    code = (
        "import sys; sys.stdin.readline(); "
        "print('hello from a stray print', flush=True); sys.stdin.read()"
    )
    session = local_check.StdioSession(python(code), dict(os.environ))
    try:
        with pytest.raises(local_check.CheckFailed, match="non-protocol output"):
            session.request("initialize", {})
    finally:
        session.stop()


def test_offline_env_removes_credentials(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "k")
    monkeypatch.setenv("YOUTUBE_MCP_ACCOUNT", "main")
    env = local_check.offline_env("/tmp/data")
    assert "YOUTUBE_API_KEY" not in env and "YOUTUBE_MCP_ACCOUNT" not in env
    assert env["YOUTUBE_MCP_DATA_DIR"] == "/tmp/data"


def test_fixture_server_answers_a_read_only_tool_call_over_stdio(tmp_path):
    """One real stdio round trip, the same path local-check's fixture-tool step uses."""
    session = local_check.StdioSession(
        local_check.server_command(fixture=True), local_check.offline_env(str(tmp_path))
    )
    try:
        assert session.initialise()["serverInfo"]["name"] == "youtube-mcp"
        body = local_check.call_summary(session, local_check.FIXTURE_VIDEO_ID)
        assert body["video"]["id"] == local_check.FIXTURE_VIDEO_ID
    finally:
        assert "exited" in session.stop()


def test_live_personal_step_is_skipped_without_account_or_client(monkeypatch):
    monkeypatch.delenv("YOUTUBE_MCP_CLIENT_SECRETS", raising=False)
    with pytest.raises(local_check.Skipped, match="--live-account"):
        local_check.step_live_personal(args())
    with pytest.raises(local_check.Skipped, match="YOUTUBE_MCP_CLIENT_SECRETS"):
        local_check.step_live_personal(args(live_account="main"))


class CannedSession:
    def __init__(self, result):
        self.result = result

    def request(self, method, params=None):
        return self.result


def test_personal_call_reports_counts_never_titles():
    body = {
        "status": "ranked",
        "source_coverage": {"source_counts": {"likes": 3, "playlists": 2}},
        "items": [{"video": {"id": "secretid001", "title": "Private interest"}}],
    }
    detail = local_check.call_personal(
        CannedSession({"structuredContent": body}), "recommend_videos", {}
    )
    assert detail == "recommend_videos status=ranked sources=likes:3,playlists:2 recommendations=1"
    assert "Private" not in detail and "secretid001" not in detail


def test_personal_call_reads_nested_recommendations():
    body = {
        "status": "ranked",
        "topic_origin": "inferred",
        "recommendations": {
            "items": [{"video": {"title": "Private"}}, {"video": {"title": "Also private"}}],
            "source_coverage": {"source_counts": {"likes": 4}, "truncated_sources": ["likes"]},
        },
    }
    detail = local_check.call_personal(
        CannedSession({"structuredContent": body}), "recommend_videos", {}
    )
    assert detail == (
        "recommend_videos status=ranked topic_origin=inferred sources=likes:4 truncated=likes "
        "recommendations=2"
    )


def test_personal_call_failure_names_the_category():
    error = {"error": {"category": "auth_required", "message": "Sign in first."}}
    with pytest.raises(local_check.CheckFailed, match="auth_required"):
        local_check.call_personal(
            CannedSession({"isError": True, "structuredContent": error}), "analyse_engagement", {}
        )
