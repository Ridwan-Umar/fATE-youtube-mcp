# Session 4 handoff to Srijan

**This is the repository's single current handoff.** Earlier handoffs remain in
Git history. Start here, then read the linked feature contracts.

- Prepared by: Kkshiteej — Person 1, with AI assistance; human review remains required.
- Prepared for: Srijan — Person 3.
- Date: 25 November 2026.
- Scope completed: the fake-read and initial-CI increment from Srijan's Session 3
  handoff (Person 1's planned Day 2). This does not complete Person 1's entire package.
- Allocation source: `fATE_PROJECT_WORK_DISTRIBUTION.md` in the parent workspace,
  outside this Git repository. The ownership assignments in that plan still apply.

## Why Srijan is next

The profile and ranking code works on snapshots that tests build by hand. Account-scoped
fake reads now exist, so Srijan can build the missing step: collecting those snapshots
through the shared provider interface, with access, limits and partial failures tested.

Nobody else has to wait. Ridwan can build discovery retrieval and adapters on the same
fake's public reads. Aditya can begin constraints and proposals; metadata reads are ready,
but writes are not.

## Working components

| Component | Ready behaviour |
|---|---|
| [Shared contracts](../src/youtube_mcp/models.py) and [limits](../src/youtube_mcp/config.py) | Frozen models, explicit missing values, shared caps |
| [Provider interfaces](../src/youtube_mcp/providers/base.py) | Synchronous public/personal/write signatures, unchanged |
| [Fake provider](fake-provider.md) | **New.** All ten reads, account isolation, partial coverage, injected failures, call log |
| [CI](../.github/workflows/ci.yml) | **New.** Locked sync, build, lint, format, offline tests and examples |
| [Scoring contract](discovery-scoring-contract.md) | Pure TF-IDF/cosine scorer, stable ties, missing-evidence semantics |
| [Personalisation contract](personalisation.md) | Snapshots, profiles and supplied-candidate ranking |
| [Fake scoring example](../examples/score_fake_provider_videos.py) | **New.** Fake reads → shared models → real scorer |

Shared models, limits, errors, provider signatures, dependencies and the lockfile are
unchanged. The server still registers no feature tools. No credentials, live provider
calls, persistence, quota or caching were introduced.

## Srijan's next bounded increment

Read [fake-provider.md](fake-provider.md) first. Then, inside the personalisation module:

1. Collect likes, subscriptions and playlists into the existing `SourceSnapshot`, taking a
   `PersonalReader` and a `PublicReader`. Check access before the first read. Subscriptions
   give channel IDs and playlists give refs and items, so resolve them through
   `get_channels` and `get_videos`.
2. Keep the combined personal total within 500. The provider limits one call only; the
   collector must reduce `max_results` as the budget is used. `max_results=0` is invalid,
   so stop calling when nothing remains.
3. Map each `Coverage` honestly into the snapshot: truncated, unavailable, and collected
   but empty are three different results. Carry unresolved IDs forward.
4. Decide which errors stop the workflow and which make one source unavailable. Access and
   quota errors should not silently become partial results.
5. Test two accounts, every non-authorised state, injected failures in each source and the
   500 boundary. For denied access, assert that every logged call has `request_made` False.
6. Run the result through the existing `recommend_videos` with the real scorer, as one
   cross-module check. Prepare the next handoff.

Decisions the current contracts leave to Srijan; record them in `personalisation.md`:

- Whether playlist refs count towards the 500 items, or only their videos.
- How a source with no remaining budget is labelled. `SourceSnapshot` does not accept a
  source as both truncated and unavailable.
- Unresolved subscribed channels. `SourceSnapshot` has `unavailable_video_ids`, but no
  field for channels.
- One unreadable playlist among several readable ones.

Suggested meaningful commits, to be made only as the work is completed:

```text
feat(personalisation): collect bounded account sources through the provider
test(personalisation): cover denied access and partial source collection
docs: record collection rules and next handoff
```

Candidate acquisition, MCP adapters, statistics and the brain skills are later Srijan
increments. Report any change needed in a shared contract before editing it.

## Shared guidance and open agreements

- Use synchronous ordinary `def` methods and the narrowest provider interface.
  Use the shared fake instead of a private mock with different behaviour.
- `None` means missing metadata; unknown duration is not zero. Shared models reject
  extra fields. Coordinate changes to shared contracts and dependencies.
- Search/upload/subscription methods return IDs; fetch metadata separately.
  Unusable IDs appear in `Collected.unavailable_ids`; unresolved handles raise
  `UNAVAILABLE_ITEM`. Preserve defined error categories and recovery guidance.
- `Coverage` distinguishes used, truncated and unavailable sources. Never claim
  a source was collected merely because an empty default exists.
- An account ID in `AccountContext` is not proof of identity. The fake also denies an
  account it has no data for; real ownership checks arrive with OAuth.
- SDK v2 uses `MCPServer` from `mcp.server`. Feature registration shape remains
  `register(server: MCPServer, provider: YouTubeProvider) -> None`.
- Metadata is untrusted data. Scoring cannot authorise writes, prove spoken
  language, enforce duration constraints or establish consent.
- Positive recommendation scores mean lexical overlap only. No calibrated quality
  threshold exists. Zero and `None` are excluded; scores are corpus-relative.
- **All:** review the four "Choices to confirm" in [fake-provider.md](fake-provider.md).
  No teammate acceptance is recorded yet.
- **Aditya and Kkshiteej:** quota-reservation signatures and the representation of
  uncertain writes, timeouts and outages are still needed before playlist integration.
  Fake writes are deliberately absent until then.
- **Ridwan and Kkshiteej:** CI validators need the agreed skill format and note schema.
- The shared error categories have none for a timeout or a provider outage, so the fake
  cannot simulate one. Adding it is a coordinated change.

## Remaining ownership

| Owner | Work still theirs |
|---|---|
| Srijan | Provider-backed source collection next; candidate acquisition coordination, MCP adapters, saved-interest counts/medians/bins, temporal comparisons, brain-refine/query, notes and full AT-03/04 evidence |
| Ridwan | Reference parsing, metadata summaries, discovery retrieval, channel upload sampling, discovery MCP adapters, brain-ingest and remaining evidence |
| Aditya | Eligibility constraints, selection, proposal lifecycle, trusted confirmation, creation/recovery and video-to-playlist |
| Kkshiteej | Live public reads next (Day 3); then OAuth, quota/cache/retries, writes, disconnect/delete, remaining CI checks, resources, local-check, setup and architecture documents, research notes and ADR 001 |

## Verification for this session

Run from the repository root:

```text
uv sync --locked
uv build
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run python examples/score_fake_provider_videos.py
```

Expected example: `fATEvid0002` and `fATEvid0003` tie and are ordered by ID although the
search listed 0003 first; `fATEvid0004` scores zero, `fATEvid0006` is unscored and
`fATEvid0010` is unavailable. These IDs are synthetic; do not request them from YouTube.

Actual checks on 25 November 2026, Windows 11 with Python 3.12.13, uv 0.12.3 and the
unchanged locked dependencies:

| Check | Result |
|---|---|
| Full offline suite before this session | 101 passed |
| Locked dependency sync | Passed |
| Package build | Passed, sdist and wheel |
| Ruff lint | Passed |
| Ruff format check | Passed, 41 Python and 6 Markdown files. Ruff also formats Python blocks in Markdown |
| Provider tests | 195 passed (192 new) |
| Full offline suite | 293 passed |
| Three offline examples | Passed; documented results returned |
| CI workflow on GitHub | **Not run**; it first runs when pushed. Workflow syntax was not checked with a linter |
| Linux | **Not run** locally; first exercised by CI |
| Live YouTube/OAuth and real MCP client | Not run |

The increment is divided into three commits; see `git log` for their hashes:

1. `feat(provider): add configurable account-scoped fake reads`
2. `test(provider): cover access failures and read isolation`
3. `ci: run locked build lint and offline tests` — includes this handoff and the
   documentation updates.

Human review and PR acceptance remain pending. Fixture tests do not establish live
access, real cache isolation, quota behaviour or full SRS acceptance.
