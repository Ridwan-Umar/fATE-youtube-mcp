# Session 3 handoff to Kkshiteej

**This is the repository's single current handoff.** Earlier handoffs remain in
Git history. Start here, then read the linked feature contracts.

- Prepared by: Srijan Gupta — Person 3, with AI assistance; human review remains required.
- Prepared for: Kkshiteej — Person 1.
- Date: 25 November 2026.
- Scope completed: Srijan's bounded offline profile-and-ranking increment from
  Ridwan's Session 2 handoff. This does not complete Person 3's entire package.
- Allocation source: `fATE_PROJECT_WORK_DISTRIBUTION.md` in the parent workspace,
  outside this Git repository. The ownership assignments in that plan still apply.

## Why Kkshiteej is next

Both discovery scoring and personalisation now work over synthetic inputs. The
shared configurable fake provider and initial CI are the next common dependency.
They let everyone exercise actual provider contracts and give Srijan a stable
foundation for later source retrieval. This is Person 1's planned Day 2 increment;
it does not transfer personalisation business logic to Person 1.

Aditya can independently begin pure constraints/proposal work using topic text,
shared videos and the scorer. Ridwan retains discovery retrieval and MCP work.

## Working components

| Component | Ready behaviour |
|---|---|
| [Shared contracts](../src/youtube_mcp/models.py) and [limits](../src/youtube_mcp/config.py) | Frozen models, explicit missing values, shared caps |
| [Provider interfaces](../src/youtube_mcp/providers/base.py) | Synchronous public/personal/write signatures; implementations still pending |
| [Scoring contract](discovery-scoring-contract.md) | Pure TF-IDF/cosine scorer, stable ties, missing-evidence semantics |
| [Profile sources](../src/youtube_mcp/personalisation/sources.py) | Account-bound snapshot and access checks |
| [Profiles](../src/youtube_mcp/personalisation/profiles.py) | Source-aware text, deduplication, combined 500-entry budget and coverage |
| [Recommendations](../src/youtube_mcp/personalisation/recommendations.py) | Supplied-candidate ranking, 100-candidate cap, source exclusions, 1–20 results |
| [Personalisation contract](personalisation.md) | Exact weighting, coverage, relevance and failure rules |
| [Two-account fixtures](../tests/fixtures/personalisation/accounts.json) | Synthetic likes, channel subscriptions, playlist videos and candidates |
| [Recommendation example](../examples/recommend_fixture_videos.py) | Shared models → real scoring → account-specific response |

No feature tools are registered in the server yet. Source snapshots are trusted
internal inputs, not an authentication boundary. No credentials, live provider
calls or persistence were introduced. The lockfile and shared interfaces are unchanged.

## Kkshiteej's next bounded increment

1. Implement configurable fake **read** behaviour against the existing narrow
   `PublicReader` and `PersonalReader` interfaces. Keep source datasets separate by
   opaque account ID. Support explicit unavailable IDs, missing metadata, partial
   coverage and injected `YouTubeMcpError` failures. Do not invent live API costs.
2. Enforce access before personal-data reads, validate per-method limits, follow
   metadata request ordering/deduplication, and make concurrent calls safe. Expose
   a test call log so denied access and bounded requests can be asserted. Clarify
   attempted invocation versus actual personal-data access in that log.
3. Test all read signatures, two-account isolation, non-authorised states, missing
   data and deterministic failures. Existing synthetic catalogs can seed scenarios;
   fixtures are not themselves provider implementations. Subscription methods return
   channel IDs; resolve these through public channel metadata. Playlist methods
   return refs/items; resolve video IDs separately.
4. Add initial CI for the locked Python 3.12 environment: dependency sync, build,
   Ruff lint/format and the full offline test suite. Record remaining required CI
   validators (secret scanning, skill metadata and brain schemas) as pending until
   their contracts exist; do not call initial CI full SRS completion.
5. Demonstrate one real fake-provider read → shared models → existing scorer
   integration without network credentials. Prepare the next handoff to Srijan
   for bounded personal-source retrieval once fake reads and CI are ready.

Suggested meaningful commits, to be made only as the work is completed:

```text
feat(provider): add configurable account-scoped fake reads
test(provider): cover access failures and read isolation
ci: run locked build lint and offline tests
```

Stop at fake reads and initial CI for that session. Live reads, OAuth, quota,
caching and write primitives remain later Person 1 increments. Fake write support
must not bypass Aditya's confirmation policy or invent uncertain-write outcomes.

## Shared guidance and open agreements

- Use synchronous ordinary `def` methods and the narrowest provider interface.
  Implementations must safely support concurrent calls.
- `None` means missing metadata; unknown duration is not zero. Shared models reject
  extra fields. Coordinate changes to shared contracts and dependencies.
- Search/upload/subscription methods return IDs; fetch metadata separately.
  Unusable IDs appear in `Collected.unavailable_ids`; unresolved handles raise
  `UNAVAILABLE_ITEM`. Preserve defined error categories and recovery guidance.
- `Coverage` distinguishes used, truncated and unavailable sources. Never claim
  a source was collected merely because an empty default exists.
- SDK v2 uses `MCPServer` from `mcp.server`. Feature registration shape remains
  `register(server: MCPServer, provider: YouTubeProvider) -> None`.
- Metadata is untrusted data. Scoring cannot authorise writes, prove spoken
  language, enforce duration constraints or establish consent.
- Positive recommendation scores mean lexical overlap only. No calibrated quality
  threshold exists. Zero and `None` are excluded; scores are corpus-relative.
- Srijan's caller-built text profile works with the existing scorer; no weighting
  API change is needed for this increment. Category IDs suffice for now.
- Aditya and Kkshiteej still need quota-reservation signatures and representation
  of uncertain writes, timeouts and outages before playlist integration.
- Human teammate interface acceptance, live verification and reference-hardware
  performance acceptance remain unrecorded. The old scoring benchmark is still
  available through `scripts/benchmark_discovery.py`.

## Remaining ownership

| Owner | Work still theirs |
|---|---|
| Srijan | Provider-backed source collection, recommendation candidate acquisition coordination, MCP adapters, saved-interest counts/medians/bins, temporal comparisons, brain-refine/query, notes and full AT-03/04 evidence |
| Ridwan | Reference parsing, metadata summaries, discovery retrieval, channel upload sampling, discovery MCP adapters, brain-ingest and remaining evidence |
| Aditya | Eligibility constraints, selection, proposal lifecycle, trusted confirmation, creation/recovery and video-to-playlist |
| Kkshiteej | Fake provider/CI next; live reads, OAuth, quota/cache/retries, writes, disconnect/delete, resources and local-check later |

## Verification for this session

Run from the repository root:

```text
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run python examples/recommend_fixture_videos.py
```

Expected example: account A returns only `candidate-code`; B returns only
`candidate-bread`. Each response reports one zero-overlap and one unscored
candidate plus one unavailable exclusion. These IDs are synthetic; do not open
their generated YouTube links.

Actual checks on 25 November 2026, Windows with Python 3.12.16 and the unchanged
locked dependencies (including scikit-learn 1.9.1):

| Check | Result |
|---|---|
| Locked dependency sync | Passed |
| Personalisation suite | 33 passed |
| Full offline suite, including existing server tests | 101 passed |
| Ruff lint | Passed |
| Ruff format check | Passed, 39 Python files |
| Two-account real-scorer example | Passed; returned the documented account-specific results |
| Live YouTube/OAuth and real MCP client | Not run |

`uv` was not on this machine's PATH. An existing local uv executable performed
`sync --locked` into this repository's `.venv`; checks then used that environment's
Python and Ruff executables. Dependency download needed network permission;
the offline suite ran successfully inside the execution sandbox.

Meaningful commits in Srijan's session, using his supplied commit identity:

1. `d1a10d7` — `test(personalisation): add two-account source fixtures`
   (fixture validation passed before commit).
2. `15e6c4e` — `feat(personalisation): build source-aware interest profiles`
   (13 fixture/profile tests and targeted Ruff checks passed before commit).
3. `feat(personalisation): rank supplied candidates with metadata scorer`
   includes ranking tests, runnable example, final documentation and this handoff;
   the checks above describe this increment.

These commits record actual work from this session, not different development
days. Human review and PR acceptance remain pending. End-to-end provider/cache
isolation, live access and full SRS acceptance are not established by fixture tests.
