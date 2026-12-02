# Fake provider and initial CI

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 25 November 2026
- **Scope:** Offline reads and initial CI. Live reads, OAuth, quota, caching and writes are
  not part of this increment.

`FakeReadProvider` in [providers/fake.py](../src/youtube_mcp/providers/fake.py) implements
the existing `PublicReader` and `PersonalReader` interfaces without changing them. Use it
in place of a private mock when a test needs provider behaviour. It supports NFR-Q2 and
SE-6, and provides fixture evidence towards TQ-2, TQ-4 and the access part of AT-03. It is
not evidence about live YouTube behaviour.

## Configure it

```python
from youtube_mcp.models import AccessState, AccountContext, Video
from youtube_mcp.providers.fake import (
    FakeAccount,
    FakeListing,
    FakePublicData,
    FakeReadProvider,
)

video = Video(id="v1", title="Python loops", channel_id="c1", channel_name="Code")
provider = FakeReadProvider(
    collected_at="2026-11-25T12:00:00Z",
    public=FakePublicData(
        videos=(video,),
        video_searches={"python": FakeListing(items=("v1",))},
    ),
    accounts=[FakeAccount(account_id="a", likes=FakeListing(items=(video,)))],
)
account = AccountContext(account_id="a", access_state=AccessState.AUTHORISED)
provider.list_liked_videos(account, 50)
```

[tests/providers/conftest.py](../tests/providers/conftest.py) builds a complete scenario
from the existing discovery and two-account catalogs. `collected_at` is required and must
include a time zone, so results do not depend on the clock. Configuration is copied when
the provider is created.

| Configuration | Meaning |
|---|---|
| `FakeListing(items=(...))` | Collected. `items=()` means collected and empty |
| `FakeListing(..., truncated=True)` | The provider holds more than it supplied, whatever limit was requested |
| `None`, or a search query that is not configured | Not collected: no items, and the source is listed in `unavailable_sources` |
| `unavailable_video_ids`, `unavailable_channel_ids` | Never usable, even if a record exists for the ID |
| `handles` | Exact handle, including `@`, to channel ID |
| `playlist_items` | Every playlist the account may open, whether owned or supplied by the user |
| `has_channel=False` | `get_own_channel` raises `CHANNEL_REQUIRED` (a Google account without a YouTube channel). With the default `True`, `channel` or a synthetic `UC-fake-<account>` channel is returned |

## Behaviour of every read

Steps run in this order, and the first failing step decides the error:

1. **Access** (personal reads only). Non-authorised state, missing context or an account
   with no configured data. `EXPIRED` raises `EXPIRED_ACCESS`; every other case raises
   `AUTHORISATION_REQUIRED`. This matches `require_access` in personalisation.
2. **Input.** Limits are 1–100 for searches and uploads, and 1–500 for personal lists and
   for the number of requested IDs. Blank text, a missing `@` and non-integer limits raise
   `INVALID_INPUT`. ID format is not checked; reference parsing belongs to discovery.
3. **Injected failure**, if one matches.
4. **Data.**

- `get_videos` and `get_channels` follow request order without duplicates. Unknown IDs,
  explicitly unavailable IDs and videos marked `UNAVAILABLE` appear once in
  `unavailable_ids`. `UNKNOWN` availability is returned as unknown.
- Listing methods keep the configured order and duplicates. Listed IDs are not checked
  against the public records; fetch metadata separately. A liked video is returned as
  configured, including its availability.
- `truncated_sources` is set when the configured listing is longer than the limit or is
  marked truncated. A listing that exactly fills the limit is not truncated.
- `missing_fields` counts `None` values in the returned items, for example
  `video_description` or `playlist_item_added_at`. It is empty when nothing was returned.
- An unresolved handle, an unknown uploads playlist and a playlist the account cannot open
  raise `UNAVAILABLE_ITEM`. Another account's playlist and a playlist that does not exist
  give the same error.
- Account data is never visible through public reads.

## Inject failures

```python
provider.inject_failure("get_videos", ErrorCategory.RATE_LIMITED, times=2)
provider.inject_failure(
    "list_liked_videos", ErrorCategory.INSUFFICIENT_SCOPE, account_id="a", times=None
)
provider.clear_failures()
```

Any defined category can be injected for any read, optionally for one account.
`times=None` repeats until cleared. Matching failures are used in the order injected.
A call rejected by access or input checks does not consume one. Nothing is random, and
there is no retry: retries belong to a later infrastructure increment.

## Read the call log

`provider.calls` returns one record per invocation, in the order the calls finished.
An attempted invocation and an access to data are separate facts:

| Outcome | `request_made` | `personal_data_accessed` |
|---|---|---|
| `access_denied` | False | False |
| `invalid_input` | False | False |
| `injected_failure` | True | False |
| `unavailable` | True | False |
| `returned`, public | True | False |
| `returned`, personal | True | True, or False when that source is not collected |

`request_made` means a real provider would have contacted YouTube at that point. It is not
a count of API pages or quota units; no costs are modelled. To prove that denied consent
caused no personal-data call, assert that `request_made` is False. The log holds requested
IDs and queries in memory only. Keep real account data out of fixtures.

Concurrent calls are safe. Configured data does not change after construction; the log and
the injected failures share one lock.

## Writes and MCP registration

`FakeReadProvider` has no write methods, so a reading feature cannot write through it by
accident. `FakeProvider` (27 November) extends it with in-memory playlist writes, quota
charging and injectable timeouts; see
[provider writes and quota](provider-writes-and-quota.md). It is a complete
`YouTubeProvider`, and its written playlists appear in its own `list_playlists` and
`list_playlist_items` reads. The registration shape is still
`register(server, provider: YouTubeProvider)`. `create_server` also accepts
`FakeReadProvider` at run time, and an MCP test calls a temporary read tool through it. An
adapter that only reads should use only the read methods.

## Choices to confirm

The interface did not define these, so teammates may ask for a change before relying on
them. The real provider should then follow the same choices.

- A playlist that cannot be opened raises `UNAVAILABLE_ITEM` instead of returning an
  unavailable source.
- A video marked `UNAVAILABLE` is reported in `unavailable_ids`, not returned as an item.
- Access is checked before the other arguments.
- `missing_fields` keys have a `video_`, `channel_` or `playlist_item_` prefix, as in
  Srijan's profile coverage.

## Initial CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs for pull requests and for
pushes to `main`. On Ubuntu with Python 3.12 and the locked dependencies it runs sync,
build, Ruff lint, Ruff format check, all offline tests and the three offline examples. It
has read-only repository permission and uses no YouTube credentials. Actions are pinned
to commits.

Still pending, so this is **not** the full CI required by SRS 6.2:

| Required check | Waiting for |
|---|---|
| Secret scanning | Tool choice; Person 1's remaining CI work |
| SKILL.md frontmatter and naming | Agreed skill format (Ridwan) and the first skills |
| Brain-note schema and broken links | Agreed note schema (Ridwan) and the first notes |
