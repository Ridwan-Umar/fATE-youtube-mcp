# Provider writes and quota reservations

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 27 November 2026
- **Status:** Reviewed by Aditya (Person 4) on 28 November 2026. The six decisions below
  are accepted for offline integration. Live provider behavior and method costs remain
  unverified.
- **Scope:** Whole-workflow quota reservations, the outcome of each playlist write and an
  offline fake for both.
- **Update, 29 November 2026 (Kkshiteej):** documented method costs, persistent spending,
  the Pacific Time daily reset, a separate search ledger, and the real provider's write
  outcomes ([real provider](youtube-provider.md)). Playlist reads now return the exact
  description, so proposal markers are readable.

Person 1 owns how a write is performed and charged. Person 4 owns confirmation,
orchestration, retries and recovery policy. Nothing here decides whether to write, whether
to retry or what to tell the user.

## Reserve the whole workflow first

[infrastructure/quota.py](../src/youtube_mcp/infrastructure/quota.py)

```python
ledger = QuotaLedger(costs={"create_playlist": c1, "insert_playlist_item": c2})

with ledger.reserve(account, {"create_playlist": 1, "insert_playlist_item": len(ids)}) as r:
    created = provider.create_playlist(account, title, description, "private", reservation=r)
    ...
```

| Question | Decision |
|---|---|
| Whose budget | One process-wide ledger. YouTube quota belongs to the Google Cloud project, not to the signed-in account, so every account draws from the same budget. Default budget: `DAILY_QUOTA_UNITS` (10,000, the course budget). |
| Account context | The reservation records `account.account_id`. A write must use a reservation for its own account, or it is rejected as `INVALID_INPUT` before any request. Public work may reserve with `account=None`. |
| What is reserved | Every planned attempt, by operation name. Units = cost × attempts. A planned retry must be in the plan; none is added automatically. |
| Refusal | If the plan needs more units than are available, `reserve` raises `QUOTA_EXCEEDED` and holds nothing. Because reserving comes before the first call, a refused workflow makes **zero** provider calls. Unknown operations, negative counts and empty plans raise `INVALID_INPUT`. |
| Charging | The provider charges one attempt **after** access and input checks and **before** the request. An attempt that is not planned, or a closed reservation, raises `QUOTA_EXCEEDED` with no request made. |
| After failure | A charged attempt stays spent, whatever the result: succeeded, failed or uncertain. This is conservative; whether YouTube charges for a failed request still needs verification. Access and input failures are not charged. |
| Lifetime | From `reserve` until `release()`. Use the context manager so leftovers return even if the workflow stops with an exception. `release()` returns only uncharged units and is idempotent. |
| Concurrency | Ledger and reservation changes are guarded by locks. Tests run 40 concurrent reservations and 20 concurrent charges against one plan; neither can overspend. With a `QuotaStore`, reservations are also held in the shared SQLite file, so separate processes cannot overspend either (`tests/infrastructure/test_quota_cross_process.py`, including four real interpreters racing for one budget). |
| Status | `ledger.status()` reports budget, spent, reserved, available and open reservations, for the planned quota-status resource. |

## Documented costs

`YOUTUBE_UNIT_COSTS` and `SEARCH_CALL_COSTS` in
[quota.py](../src/youtube_mcp/infrastructure/quota.py), from Google's
[quota cost table](https://developers.google.com/youtube/v3/determine_quota_cost) and method
pages, read 29 November 2026:

| Operation | API method | Units |
|---|---|---|
| `get_videos`, `list_liked_videos` | `videos.list` | 1 per page |
| `get_channels`, `get_channel_by_handle` | `channels.list` | 1 per page |
| `list_upload_video_ids`, `list_playlist_items` | `playlistItems.list` | 1 per page |
| `list_playlists` | `playlists.list` | 1 per page |
| `list_subscribed_channel_ids` | `subscriptions.list` | 1 per page |
| `create_playlist` | `playlists.insert` | 50 |
| `insert_playlist_item` | `playlistItems.insert` | 50 |
| `search_video_ids`, `search_channel_ids` | `search.list` | 1 call from a separate 100-call daily allowance |

Default allocation: 10,000 units per day for all other endpoints, plus 100 `search.list`
calls. Quotas reset at midnight Pacific Time. Every request, including an invalid one, costs
at least one unit. Google notes the default quota may change, so re-check before live use.
Use one `QuotaLedger(YOUTUBE_UNIT_COSTS)` and one
`QuotaLedger(SEARCH_CALL_COSTS, budget_units=SEARCH_DAILY_CALLS)`; the runtime creates both.

## Persistence and daily reset

- `QuotaLedger(..., store=QuotaStore(path))` saves spent units per Pacific Time day in SQLite,
  so a restart does not forget spending. The search ledger shares the file under its own name.
- When the Pacific Time date changes, spending starts again from zero. Units held by open
  reservations stay held across the reset.
- Several processes sharing one file share **one budget**. Each open reservation is a row in
  the file; `reserve` deletes expired rows, then checks stored spending plus every unexpired
  hold and inserts its own row inside one `BEGIN IMMEDIATE` transaction, which SQLite
  serialises across connections. Two processes reserving at the same moment therefore cannot
  together exceed the budget. `status()` reports the holds of all processes.
- Each stored reservation has a 15-minute lease (`RESERVATION_LEASE_SECONDS`), renewed by every
  charge. A process that crashes without releasing returns its uncharged units when the lease
  ends. A charge may renew an expired lease until another reservation reclaims it.
  After reclamation the old workflow receives `quota_exceeded` before the request.
- `QuotaStatus` adds `quota_day` and `persistent`.

Reads still do not take a reservation inside the provider. A workflow that wants its reads
budgeted reserves them (one attempt per page) and wraps each call in `retry_safe_read`.

## Outcome of each write

[providers/base.py](../src/youtube_mcp/providers/base.py) and `WriteResult` in
[models.py](../src/youtube_mcp/models.py)

```python
create_playlist(account, title, description, privacy, *, reservation) -> WriteResult
insert_playlist_item(account, playlist_id, video_id, position, *, reservation) -> WriteResult
```

Steps run in this order. The first three **raise** `YouTubeMcpError` and make no request.
After the request is made, the method **returns** a `WriteResult` and does not raise.

1. **Access.** Expired access raises `EXPIRED_ACCESS`; any other unauthorised state raises
   `AUTHORISATION_REQUIRED`. Not charged.
2. **Input.** Blank title or IDs, a non-text description, privacy other than `private`,
   `unlisted` or `public`, a negative or non-integer position, and a missing or other
   account's reservation raise `INVALID_INPUT`. Not charged.
3. **Charge.** `QUOTA_EXCEEDED` if the reservation has no attempt of this operation left.
4. **One request.** Never repeated inside the provider.

| `status` | Meaning | Fields | Example |
|---|---|---|---|
| `succeeded` | YouTube confirmed the change | `remote_id` | `{"status":"succeeded","remote_id":"fake-playlist-1"}` |
| `failed` | YouTube answered with an error; nothing changed | `error` (category, message, recovery) | `{"status":"failed","error":{"category":"rate_limited",...}}` |
| `uncertain` | No answer arrived (timeout, lost connection); the change may exist | neither | `{"status":"uncertain"}` |

The model rejects any other combination of fields. Errors YouTube reports after receiving
the request, such as an unknown playlist or video, are `failed` results, not exceptions.

### Settling an uncertain write

The provider never resolves uncertainty itself and never retries. The caller can gather
read evidence, which the fake supports:

| Write | Evidence | Settled as applied | Settled as not applied | Manual inspection |
|---|---|---|---|---|
| `create_playlist` | `list_playlists` before the attempt and after it | Exactly one new playlist ID with the proposal ID/version marker | Only after a complete read and measured propagation interval establish absence; not verified yet | Several marker matches, a truncated listing, or inconclusive timing |
| `insert_playlist_item` | `list_playlist_items` of the known playlist, before and after | The exact video appears at the expected position | Only after measured propagation behavior establishes absence; not verified yet | Truncated listing, timing uncertainty or concurrent edits by the user |

On the real API a newly written item might not appear in reads immediately. Until that is
verified, absence in a read is not proof of "not applied"; keep the write uncertain and request
manual inspection. A retry after an uncertain write needs explicit policy and an explicitly
planned attempt.

`PlaylistRef` now carries `description: str | None`: the exact text YouTube returned (`None`
only if not supplied). The fake returns the written description for playlists it created,
to the owning account only, including after `TIMEOUT_AFTER_EFFECT`. The real provider maps
`snippet.description` from `playlists.list part=snippet`. Coverage counts
`playlist_description` when it is missing, and truncation is still reported, so a marker's
absence in a partial read settles nothing. Tests: `tests/providers/test_fake_markers.py`.
See [playlist marker evidence](../brain/resources/playlist-write-reconciliation.md).

## Offline fake

`FakeProvider` in [providers/fake.py](../src/youtube_mcp/providers/fake.py) is a complete
`YouTubeProvider`: the existing configurable reads plus in-memory writes.
`FakeReadProvider` still has no write methods.

```python
provider = FakeProvider(collected_at="2026-11-27T12:00:00Z", public=..., accounts=[...])
provider.inject_write_fault("create_playlist", WriteFault.TIMEOUT_AFTER_EFFECT)
provider.inject_write_fault(
    "insert_playlist_item", WriteFault.FAIL, category=ErrorCategory.RATE_LIMITED, times=2
)
```

| Fault | Result | Remote change |
|---|---|---|
| none | `succeeded` with a deterministic ID (`fake-playlist-N`, `fake-item-N`) | yes |
| `FAIL` | `failed` with the injected category | no |
| `TIMEOUT_BEFORE_EFFECT` | `uncertain` | no |
| `TIMEOUT_AFTER_EFFECT` | `uncertain` | yes |

- Created playlists and inserted items appear in later `list_playlists` and
  `list_playlist_items` reads for the same account only.
- Only playlists created through the fake accept insertions. Others give a `failed`
  `UNAVAILABLE_ITEM` result. An unknown video does the same; a position past the end gives
  `failed` `INVALID_INPUT`.
- Each write adds one `CallRecord`. New outcomes are `quota_refused`, `write_failed` and
  `uncertain`. `remote_effect` shows whether the fake's state changed, even when the caller
  was told `uncertain`.
- Faults can target one account, `times=None` repeats, and `clear_failures()` clears read
  failures and write faults.

### Required call counts

| Scenario | Provider calls | Test |
|---|---|---|
| Reservation refused for a playlist and two insertions | 0 | `test_refused_reservation_makes_zero_provider_calls` |
| Timeout after the playlist was created | 1 attempt, `uncertain`, `remote_effect` true, no insertion attempted | `test_timeout_after_effect_is_uncertain_after_exactly_one_attempt` |
| Repeated failure with no retry planned | 1 | `test_no_write_is_retried_automatically` |
| Explicit retry beyond the plan | 1 request, then `quota_refused` with no request | `test_an_explicit_retry_needs_a_planned_attempt` |

## Safe-read retries

`retry_safe_read` in [infrastructure/reliability.py](../src/youtube_mcp/infrastructure/reliability.py)
wraps a single read call:

```python
retry_safe_read(lambda: provider.search_video_ids(query, 50), reservation=r, operation="search")
```

- One attempt, then at most `MAX_SAFE_READ_RETRIES` (2) retries, only after
  `RATE_LIMITED`. Access, scope, quota, input and missing-item errors are raised at once.
- Waits 1 s, then 2 s. The sleep function is injectable, so tests do not wait.
- With a reservation, every attempt is charged first. A retry that was not planned is
  refused with `QUOTA_EXCEEDED` and makes no request.
- It is for reads only. No helper retries writes.

The real provider maps a read timeout or connection error to `RATE_LIMITED` (retryable here)
and a write timeout, connection loss or 5xx answer to `uncertain`.

## Run it

```text
uv run --locked pytest tests/infrastructure tests/providers/test_fake_writes.py
uv run --locked python examples/fake_write_outcomes.py
```

## Aditya's decisions, 28 November 2026

1. **Result shape.** Accepted. Pre-request access, input and quota errors raise. Once a
   provider request is made, the method returns `WriteResult` with success, definite
   failure or uncertain outcome. Creation orchestration records each result and stops on
   failure or uncertainty.
2. **Plan contents.** Reserve every planned attempt before the first write. The initial
   creation plan includes one playlist creation and one insertion per approved video.
   Writes do not retry automatically. A recovery attempt requires a fresh plan and approval
   if it changes the approved operation.
3. **Reservation span.** Acquire the complete reservation after verified user approval and
   before the creation workflow's first provider call. It includes one `get_videos` recheck,
   one create attempt and one insert per approved item. Hold it through the last attempted
   insert, then release unused units after failure or uncertainty. Do not reserve quota while
   a proposal awaits review. Recovery reads reserve and charge their own one-page plans.
4. **Creation evidence.** A unique title and before/after title search are insufficient
   when names can collide or reads can be incomplete. The exact provider description includes
   a server-generated proposal ID/version marker. Expose it through account-scoped playlist
   reads. Until the real provider can return this marker and its read behavior is verified,
   ambiguous evidence requires manual inspection. See [ADR-004](adr/004-playlist-confirmation.md).
5. **Insertion target.** Only playlists created by this workflow are in scope. Existing
   user playlists are not write targets.
6. **Privacy values.** Permit `private`, `unlisted` and `public` in proposals. Default to
   `private`, display the chosen value and require approval bound to that exact version.

These choices govern offline integration. Actual YouTube costs, propagation delay and the
real client's human-confirmation interaction remain unverified. See
[ADR-004](adr/004-playlist-confirmation.md) for confirmation requirements.

## Playlist creation orchestration

`PlaylistCreationService` in [playlists/creation.py](../src/youtube_mcp/playlists/creation.py)
uses the same account-scoped `ProposalStore`, provider and quota ledger as the rest of the
runtime. It asks an injected confirmation gate to approve a digest of the exact proposal,
account, action and remaining item order. The default gate raises `authorisation_required`.
Resolver-based MCP write tools are registered only when
`YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true`, which must remain false until a real client's human
confirmation flow has been verified. The production adapter checks write-scope consent before
the creation service's first YouTube API call.

After approval, creation reserves the metadata recheck and every planned write before its first
provider call. It checks that each selected video still matches its saved title, duration,
declared language, availability and live status, and that duration and strict language
constraints still hold. It then creates one playlist with the exact saved description plus the
proposal marker and inserts items in saved order. It stops on the first failure or uncertain
write. Completed calls replay durable results without provider calls.

`resume` reconciles uncertainty first, then checks that the current remote item order still equals
the recorded inserted prefix. A mismatch requires manual inspection. It then requires a fresh
confirmation and reservation before remaining insertions. A unique exact marker line in a complete playlist listing settles a create
as applied; a zero-match listing remains uncertain. Truncation, unavailable listing data, missing
descriptions or multiple markers require manual inspection. An insertion settles as applied only
when the readback matches the expected order. These are offline policies; real YouTube
read-after-write timing remains unmeasured. See [ADR-004](adr/004-playlist-confirmation.md).
