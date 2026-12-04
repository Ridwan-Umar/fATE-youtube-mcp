"""OAuth state, protected token storage and disconnection, without a browser or network."""

import json

import pytest

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.auth import (
    READ_SCOPE,
    WRITE_SCOPE,
    Access,
    AuthManager,
    ConsentDenied,
    TokenStore,
    check_account_id,
    ensure_outside_repository,
    has_access,
)
from youtube_mcp.models import AccessState, AccountContext


class FakeCredentials:
    def __init__(self, info):
        self.info = dict(info)
        self.token = info.get("token")
        self.refresh_token = info.get("refresh_token")
        self.scopes = info.get("scopes")
        self.granted_scopes = None
        self._valid = info.get("valid", True)
        self.refresh_error = info.get("refresh_error")
        self.refreshed = 0

    @property
    def valid(self):
        return self._valid

    @property
    def expired(self):
        return not self._valid

    def refresh(self, request):
        self.refreshed += 1
        if self.refresh_error:
            raise RuntimeError(self.refresh_error)
        self._valid = True
        self.token = "new-access-token"

    def to_json(self):
        return json.dumps({**self.info, "token": self.token, "valid": self._valid})


def token(scopes=(READ_SCOPE,), **extra):
    return json.dumps(
        {"token": "access", "refresh_token": "refresh", "scopes": list(scopes), **extra}
    )


@pytest.fixture
def tokens(tmp_path):
    return TokenStore(tmp_path / "tokens")


def manager(tokens, *, consent=None, revoke=lambda t: True, secrets=None):
    return AuthManager(
        tokens,
        client_secrets=secrets,
        load_credentials=lambda text: FakeCredentials(json.loads(text)),
        run_consent=consent or (lambda path, scopes: pytest.fail("no consent expected")),
        make_request=lambda: object(),
        revoke=revoke,
    )


def test_scope_rules():
    assert has_access([READ_SCOPE], Access.READ)
    assert not has_access([READ_SCOPE], Access.WRITE)
    assert has_access([WRITE_SCOPE], Access.READ) and has_access([WRITE_SCOPE], Access.WRITE)
    assert has_access(["https://www.googleapis.com/auth/youtube.force-ssl"], Access.WRITE)
    assert not has_access([], Access.READ)


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "a" * 65, "-lead", "a b", None, 3])
def test_account_ids_are_restricted(bad):
    with pytest.raises(YouTubeMcpError) as excinfo:
        check_account_id(bad)
    assert excinfo.value.info.category == ErrorCategory.INVALID_INPUT


def test_token_store_refuses_a_repository_directory(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    with pytest.raises(YouTubeMcpError):
        TokenStore(tmp_path / "repo" / "tokens")
    with pytest.raises(YouTubeMcpError):
        ensure_outside_repository(tmp_path / "repo" / "deep" / "dir")


def test_states_without_network(tokens):
    auth = manager(tokens)
    assert auth.account_context("alice").access_state == AccessState.AUTHORISATION_REQUIRED
    tokens.save("alice", token())
    assert auth.account_context("alice").access_state == AccessState.AUTHORISED
    tokens.save("bob", token(refresh_token=None, valid=False))
    assert auth.account_context("bob").access_state == AccessState.EXPIRED


def test_token_files_are_per_account_and_never_shared(tokens):
    tokens.save("alice", token())
    assert tokens.load("bob") is None
    assert tokens.accounts() == ("alice",)
    assert not list(tokens.directory.glob("*.tmp"))


def test_authorise_stores_token_with_requested_scope(tokens, tmp_path):
    secrets = tmp_path / "client.json"
    secrets.write_text("{}")
    requested = []

    def consent(path, scopes):
        requested.append(scopes)
        return FakeCredentials(json.loads(token(scopes=scopes)))

    auth = manager(tokens, consent=consent, secrets=secrets)
    assert auth.authorise("alice", Access.READ).access_state == AccessState.AUTHORISED
    assert auth.authorise("alice", Access.WRITE).access_state == AccessState.AUTHORISED
    assert requested == [[READ_SCOPE], [WRITE_SCOPE]]
    assert auth.granted_access("alice") == {Access.READ, Access.WRITE}


def test_denied_consent_is_recorded(tokens, tmp_path):
    secrets = tmp_path / "client.json"
    secrets.write_text("{}")

    def deny(path, scopes):
        raise ConsentDenied()

    auth = manager(tokens, consent=deny, secrets=secrets)
    assert auth.authorise("alice").access_state == AccessState.DENIED
    assert auth.account_context("alice").access_state == AccessState.DENIED
    with pytest.raises(YouTubeMcpError) as excinfo:
        auth.credentials_for(auth.account_context("alice"), Access.READ)
    assert excinfo.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED


def test_unticked_scope_counts_as_denied(tokens, tmp_path):
    secrets = tmp_path / "client.json"
    secrets.write_text("{}")
    auth = manager(
        tokens,
        consent=lambda path, scopes: FakeCredentials(json.loads(token(scopes=[]))),
        secrets=secrets,
    )
    assert auth.authorise("alice").access_state == AccessState.DENIED
    assert tokens.load("alice") is None


def test_authorise_needs_client_configuration(tokens):
    with pytest.raises(YouTubeMcpError) as excinfo:
        manager(tokens).authorise("alice")
    assert excinfo.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED


def test_credentials_require_sufficient_scope(tokens):
    tokens.save("alice", token(scopes=[READ_SCOPE]))
    auth = manager(tokens)
    context = auth.account_context("alice")
    assert auth.credentials_for(context, Access.READ).token == "access"
    with pytest.raises(YouTubeMcpError) as excinfo:
        auth.credentials_for(context, Access.WRITE)
    assert excinfo.value.info.category == ErrorCategory.INSUFFICIENT_SCOPE


def test_expired_access_token_is_refreshed_and_saved(tokens):
    tokens.save("alice", token(valid=False))
    auth = manager(tokens)
    credentials = auth.credentials_for(auth.account_context("alice"), Access.READ)
    assert credentials.refreshed == 1
    assert json.loads(tokens.load("alice"))["token"] == "new-access-token"


def test_revoked_refresh_token_marks_account_revoked(tokens):
    tokens.save("alice", token(valid=False, refresh_error="invalid_grant: Token has been revoked"))
    auth = manager(tokens)
    with pytest.raises(YouTubeMcpError) as excinfo:
        auth.credentials_for(auth.account_context("alice"), Access.READ)
    assert excinfo.value.info.category == ErrorCategory.EXPIRED_ACCESS
    assert auth.account_context("alice").access_state == AccessState.REVOKED
    assert tokens.load("alice") is None


def test_temporary_refresh_failure_keeps_the_token(tokens):
    tokens.save("alice", token(valid=False, refresh_error="connection reset"))
    auth = manager(tokens)
    with pytest.raises(YouTubeMcpError) as excinfo:
        auth.credentials_for(auth.account_context("alice"), Access.READ)
    assert excinfo.value.info.category == ErrorCategory.RATE_LIMITED
    assert tokens.load("alice") is not None


def test_errors_never_contain_token_content(tokens):
    tokens.save(
        "alice",
        token(scopes=[READ_SCOPE], token="SECRET-ACCESS-123", refresh_token="SECRET-REFRESH-456"),
    )
    auth = manager(tokens)
    with pytest.raises(YouTubeMcpError) as excinfo:
        auth.credentials_for(auth.account_context("alice"), Access.WRITE)
    text = json.dumps(excinfo.value.info.model_dump()) + str(excinfo.value)
    assert "SECRET" not in text


def test_a_context_for_another_account_cannot_use_this_token(tokens):
    tokens.save("alice", token())
    auth = manager(tokens)
    forged = AccountContext(account_id="bob", access_state=AccessState.AUTHORISED)
    with pytest.raises(YouTubeMcpError) as excinfo:
        auth.credentials_for(forged, Access.READ)
    assert excinfo.value.info.category == ErrorCategory.AUTHORISATION_REQUIRED


def test_disconnect_revokes_and_verifies_deletion(tokens):
    tokens.save("alice", token())
    tokens.save("bob", token())
    revoked = []
    purged = []

    def cache_purger(account_id):
        purged.append(account_id)
        return True

    auth = manager(tokens, revoke=lambda t: revoked.append(t) or True)
    report = auth.disconnect("alice", purgers=[cache_purger])

    assert report.verified and report.remote_revocation == "revoked"
    assert report.failed == ()
    assert revoked == ["refresh"] and purged == ["alice"]
    assert tokens.load("alice") is None and tokens.load("bob") is not None
    assert auth.account_context("alice").access_state == AccessState.AUTHORISATION_REQUIRED


def test_failed_deletion_is_never_reported_as_success(tokens):
    tokens.save("alice", token())

    def stuck_purger(account_id):
        return False

    def broken_purger(account_id):
        raise OSError("disk")

    report = manager(tokens, revoke=lambda t: False).disconnect(
        "alice", purgers=[stuck_purger, broken_purger]
    )
    assert not report.verified
    assert set(report.failed) == {"stuck_purger", "broken_purger"}
    assert report.remote_revocation == "failed"


def test_disconnect_without_token(tokens):
    report = manager(tokens).disconnect("alice")
    assert report.verified and report.remote_revocation == "no_token"


def test_refresh_failure_during_a_request_marks_a_revoked_account(tokens):
    """D-08: Google revoked the grant while a still-valid access token was stored."""
    tokens.save("alice", token())
    auth = manager(tokens)
    error = auth.refresh_failure("alice", RuntimeError("invalid_grant: Token has been revoked"))
    assert error.info.category == ErrorCategory.EXPIRED_ACCESS
    assert auth.account_context("alice").access_state == AccessState.REVOKED
    assert tokens.load("alice") is None


def test_temporary_refresh_failure_during_a_request_keeps_the_token(tokens):
    tokens.save("alice", token())
    auth = manager(tokens)
    error = auth.refresh_failure("alice", RuntimeError("connection reset"))
    assert error.info.category == ErrorCategory.RATE_LIMITED
    assert auth.account_context("alice").access_state == AccessState.AUTHORISED
