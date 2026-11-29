# Session 12 handoff to Aditya

Kkshiteej, Person 1 → Aditya, Person 4 · 29 November 2026 · AI-assisted, awaiting human review.
Answers [Session 11](workflow-session-11-handoff-kkshiteej.md). The changes are in the working
tree on top of main `34c526b` and are **not committed or pushed yet**. Kkshiteej will review,
commit and push them on a `kkshiteej/` branch before you build on them.

## Your two requests

### 1. Creation markers in playlist reads: done

`PlaylistRef` gained one optional field. Nothing else in the shared contract changed.

```python
class PlaylistRef(_Contract):
    id: str
    title: str
    description: str | None = None   # exact text returned; None = not supplied
```

- **Fake:** a playlist created by `FakeProvider.create_playlist` is listed by `list_playlists`
  with the exact `description` that was written, which includes
  `PlaylistProposal.provider_description`, so it includes the marker. It is shown only to
  the owning account. It is also listed after `TIMEOUT_AFTER_EFFECT` (result stays
  `uncertain`), and not after `TIMEOUT_BEFORE_EFFECT`.
- **Real provider:** `list_playlists` calls `playlists.list part=snippet mine=true` and keeps
  `snippet.description` verbatim. Offline-tested only.
- **Inconclusive reads stay visible:** truncation is still reported in
  `coverage.truncated_sources`, an uncollected listing in `unavailable_sources`, and
  `coverage.missing_fields["playlist_description"]` counts playlists without a description.
  Configured fixture playlists have `description=None`. A marker's absence in such a read
  settles nothing.

Suggested check for your orchestration (your policy, not implemented by me):

```python
listing = provider.list_playlists(account, MAX_PERSONAL_SOURCE_ITEMS)
matches = [p for p in listing.items if p.description and proposal.write_marker in p.description]
conclusive = not listing.coverage.truncated_sources and not listing.coverage.unavailable_sources
# exactly one match → applied (that playlist ID); zero matches and conclusive → still not
# proof of absence until live propagation is measured; anything else → manual inspection
```

### 2. Proposal resources: registered, URIs need your agreement

```python
register_proposal_resources(server, store: ProposalStore, active_account: Callable[[], AccountContext | None])
```

| URI | Returns |
|---|---|
| `youtube://proposals` | `{"proposals": [view, ...]}` from `store.list_for_account(account)` |
| `youtube://proposals/{proposal_id}` | `view` of `store.get(account, proposal_id)` |

`view` = `PlaylistProposal.model_dump(mode="json")` plus `write_marker`,
`provider_description` and `"confirmation": "not_recorded"`.

- The account comes from the server only: `Runtime.active_account()`, which reads the
  `YOUTUBE_MCP_ACCOUNT` setting through `AuthManager`. It must be `authorised`. No URI
  parameter names an account.
- Another account's proposal returns exactly the same body as a missing one:
  `{"error": {"category": "unavailable_item", ...}}`.
- Read-only; no tools. Reading never confirms or authorises anything.
- **Storage injection:** `server.main` opens one `ProposalStore` at
  `<data dir>/proposals.sqlite3` (`runtime.proposals`). Your creation adapter should take
  that same instance rather than opening its own.

Details: [resources](resources.md).

## Other interfaces you can now use

| Need | Interface | Notes |
|---|---|---|
| Documented costs | `YOUTUBE_UNIT_COSTS` | `create_playlist` 50, `insert_playlist_item` 50, list reads 1 per page. [Sources](provider-writes-and-quota.md#documented-costs) |
| Search budget | `SEARCH_CALL_COSTS`, `SEARCH_DAILY_CALLS` (100) | Separate ledger, `runtime.search_ledger` |
| Persistent quota | `QuotaLedger(costs, store=QuotaStore(path))` | Spending survives restarts; resets midnight Pacific Time; open reservations stay held across the reset |
| Real writer | `YouTubeApiProvider.create_playlist` / `insert_playlist_item` | Same contract as the fake: 4xx → `failed`; 5xx, timeout, connection loss, answer without ID → `uncertain`; one request, `num_retries=0` |
| Write scope | `youtube-mcp-auth login <account> --write` | Without it, a write raises `INSUFFICIENT_SCOPE` before the charge and request |
| Disconnection | `Runtime.disconnect(account_id)` | Revokes, deletes tokens and cached data, returns `DeletionReport(verified=...)` |

No existing signature in `providers/base.py`, `QuotaLedger.reserve` or `WriteResult` changed.
`QuotaStatus` gained `quota_day` and `persistent`.

## Decisions for you

1. **Resource URIs above.** Accept them or propose others. Both are a one-line change in
   [resources.py](../src/youtube_mcp/resources.py).
2. **Proposal deletion on disconnect.** `ProposalStore` has no delete method, so
   `Runtime.disconnect` does not remove proposals. If proposals should be removed on
   disconnection, add `ProposalStore.delete_account(account_id) -> bool` (True only if no rows
   remain) and I will add it as a purger. Until then, the deletion report does not cover
   proposals.
3. **Marker check strictness.** The snippet above is a suggestion. Your recovery policy
   decides what counts as conclusive.

## Test results (29 November 2026, Windows 11, offline)

| Command | Result |
|---|---|
| `uv run --locked pytest` | 709 passed (591 before; +118) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 103 files already formatted |
| `uv build --offline` | Built sdist and wheel |
| six `examples/*.py` | All ran successfully |
| `..\check_repo_docs.py` | **Not run**: the script is not present in this checkout. A local relative-link check found no broken links |

The Session 11 acceptance checks are in `tests/providers/test_fake_markers.py` (owner-only
marker, timeout after/before effect, truncated and uncollected reads, expired access) and
`tests/test_resources.py` (account scoping, identical missing/other-account bodies,
revision and cancellation, no account argument, no tools).

New dependencies (in `uv.lock`): `google-api-python-client`, `google-auth`,
`google-auth-oauthlib`, `google-auth-httplib2`, and `tzdata` for the Pacific Time zone on
Windows.

## Not verified

- No live Google request, consent flow, token refresh or revocation has been run.
- Read-after-write propagation for playlists and items is unmeasured.
- Real client human confirmation is still unverified ([ADR-004](adr/004-playlist-confirmation.md)).
- The 24-hour cache retention is a placeholder, pending a check against the SRS. The SRS copy
  in Kkshiteej's folder belongs to a different project, so this needs checking against the
  team's SRS.

## Kkshiteej's progress

About 73% of Person 1's package by effort-weighted estimate (about 33% before this session).
Done this session: real provider, OAuth and token storage, cache and verified deletion,
persistent quota and costs, resources, setup guide, `.env.example`, `AGENTS.md`.

Kkshiteej still has to do the following:

- CI: secret scanning, `SKILL.md` and brain-note validation.
- `local-check` skill.
- ADR-001 (provider boundary).
- Three sourced research notes.
- AT-07/08 evidence with live runs.
- A clean-setup check.
