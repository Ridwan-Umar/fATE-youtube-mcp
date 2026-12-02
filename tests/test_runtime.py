"""Runtime wiring, settings and the auth CLI. No network, no credentials."""

import json

import pytest

from youtube_mcp import cli
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.auth import READ_SCOPE, Access
from youtube_mcp.models import AccessState, AccountContext
from youtube_mcp.providers.cached import CachedProvider
from youtube_mcp.providers.youtube import GoogleServices, YouTubeApiProvider
from youtube_mcp.runtime import Settings, build_runtime


def stored_token(refresh_token="r"):
    """The shape google-auth writes with Credentials.to_json()."""
    return json.dumps(
        {
            "refresh_token": refresh_token,
            "client_id": "client.apps.googleusercontent.com",
            "client_secret": "client-secret",
            "token_uri": "https://oauth2.googleapis.com/token",
            "scopes": [READ_SCOPE],
        }
    )


@pytest.fixture
def runtime_for(tmp_path):
    made = []

    def make(**settings):
        runtime = build_runtime(Settings(data_dir=tmp_path / "data", **settings))
        made.append(runtime)
        return runtime

    yield make
    for runtime in made:
        runtime.close()


def test_settings_from_environment(tmp_path):
    settings = Settings.from_env(
        {
            "YOUTUBE_MCP_DATA_DIR": str(tmp_path),
            "YOUTUBE_API_KEY": "k",
            "YOUTUBE_MCP_CLIENT_SECRETS": str(tmp_path / "c.json"),
            "YOUTUBE_MCP_ACCOUNT": "main",
        }
    )
    assert settings.data_dir == tmp_path and settings.api_key == "k"
    assert settings.account_id == "main"
    assert settings.playlist_writes_enabled is False
    assert Settings.from_env({"YOUTUBE_MCP_DATA_DIR": str(tmp_path)}).api_key is None
    assert (
        Settings.from_env(
            {
                "YOUTUBE_MCP_DATA_DIR": str(tmp_path),
                "YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES": "true",
            }
        ).playlist_writes_enabled
        is True
    )
    with pytest.raises(ValueError, match="must be true or false"):
        Settings.from_env(
            {
                "YOUTUBE_MCP_DATA_DIR": str(tmp_path),
                "YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES": "sometimes",
            }
        )


def test_no_credentials_means_no_provider(runtime_for):
    runtime = runtime_for()
    assert runtime.provider is None
    assert runtime.active_account() is None
    assert runtime.ledger.status().persistent is True


def test_api_key_gives_a_cached_real_provider(runtime_for):
    runtime = runtime_for(api_key="test-key")
    assert isinstance(runtime.provider, CachedProvider)
    assert isinstance(runtime.provider.inner, YouTubeApiProvider)


def test_data_directory_inside_a_repository_is_refused(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    with pytest.raises(YouTubeMcpError):
        build_runtime(Settings(data_dir=tmp_path / "repo" / "data"))


def test_active_account_comes_from_server_settings(runtime_for):
    runtime = runtime_for(account_id="main")
    assert runtime.active_account().access_state == AccessState.AUTHORISATION_REQUIRED
    runtime.auth.tokens.save("main", stored_token())
    assert runtime.active_account().access_state == AccessState.AUTHORISED


def test_disconnect_purges_tokens_and_cache(runtime_for):
    runtime = runtime_for()
    runtime.auth.tokens.save("main", stored_token())
    account = AccountContext(account_id="main", access_state=AccessState.AUTHORISED)
    runtime.cache.put(account, "listing", "likes:5", [1])
    report = runtime.disconnect("main", revoke_remote=False)
    assert report.verified and set(report.removed) >= {"token", "cache", "proposals"}
    assert runtime.cache.count(account) == 0
    assert runtime.auth.tokens.load("main") is None


def test_google_services_build_offline_without_a_request():
    service = GoogleServices(api_key="test-key", auth=None).public()
    request = service.videos().list(part="snippet", id="abc")
    assert "key=test-key" in request.uri and "id=abc" in request.uri


def test_google_services_report_missing_configuration():
    with pytest.raises(YouTubeMcpError) as excinfo:
        GoogleServices(api_key=None, auth=None).public()
    assert excinfo.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED
    account = AccountContext(account_id="main", access_state=AccessState.AUTHORISED)
    with pytest.raises(YouTubeMcpError):
        GoogleServices(api_key=None, auth=None).personal(account, Access.READ)


def test_cli_status_and_logout(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("YOUTUBE_MCP_DATA_DIR", str(tmp_path / "data"))
    assert cli.main(["status"]) == 0
    assert "No accounts" in capsys.readouterr().out

    runtime = build_runtime(Settings(data_dir=tmp_path / "data"))
    secret = stored_token(refresh_token="SECRET-R")
    runtime.auth.tokens.save("main", secret)
    runtime.close()

    assert cli.main(["status", "main"]) == 0
    out = capsys.readouterr().out
    assert "main: authorised [read]" in out and "SECRET" not in out

    assert cli.main(["logout", "main", "--keep-remote"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["verified"] is True and "SECRET" not in captured.out
    # NFR-S3: the person is told that YouTube-side data is not deleted.
    assert "YouTube account are unchanged" in captured.err


def test_cli_login_without_client_configuration_fails_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("YOUTUBE_MCP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("YOUTUBE_MCP_CLIENT_SECRETS", raising=False)
    assert cli.main(["login", "main"]) == 2
    assert "authorisation_required" in capsys.readouterr().err
