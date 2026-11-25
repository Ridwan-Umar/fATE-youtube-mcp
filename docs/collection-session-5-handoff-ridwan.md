# Session 5 handoff to Ridwan

**This is the repository's single current handoff.** Earlier handoffs remain in
Git history. Prepared by Srijan Gupta (Person 3), with AI assistance, on
26 November 2026. Human review remains required.

## Completed bounded increment

Srijan completed the collection task from Kkshiteej's Session 4 handoff:

- [Collector](../src/youtube_mcp/personalisation/collection.py) accepts the narrow
  personal/public readers, checks access, collects and resolves all three sources.
- One combined 500-item collection budget includes playlist references and entries.
  Calls stop at zero; metadata lookups do not double-count listed IDs.
- Partial failures, unavailable IDs, skipped sources and pagination are disclosed.
  Access/scope/quota/rate-limit errors stop the workflow without retries.
- The existing profile and ranking workflow now consumes real fake-provider reads.
  Missing metadata cannot reintroduce source videos as recommendations.
- [Collection tests](../tests/personalisation/test_collection.py) add 54 cases,
  including two accounts, concurrent integration, denied access, source failures,
  recovery, metadata exclusion and the combined limit.

Read [personalisation.md](personalisation.md) for exact collection rules and
Srijan's progress against the main work distribution. Snapshot additions are local
to personalisation and defaulted for existing callers. Shared contracts, dependency
versions and lockfile are unchanged. No feature tools, live API calls, OAuth,
quota reservations, caches or writes were added.

## Why Ridwan is next

The provider, source collection and ranking pieces now work together offline.
Bounded public candidate retrieval is the next missing connection. It belongs to
Ridwan's discovery package; Srijan retains the later integration into personal
recommendations. This hands off an existing Person 2 responsibility, not all of
the unfinished project. Aditya can independently begin constraints and proposals.

## Ridwan's next bounded task

1. Read [scoring contract](discovery-scoring-contract.md) and
   [fake provider contract](fake-provider.md). Implement a small public video
   candidate-retrieval service against `PublicReader` and the existing shared fake.
2. Start with an explicit nonblank topic query and bounded `search_video_ids`, then
   `get_videos`. Keep candidate retrieval separate from metadata scoring. Preserve
   search/truncation/missing-ID coverage and deduplicate before scoring.
3. Accept caller-supplied excluded video IDs, including Srijan's fetched source IDs.
   Keep the candidate pool at most 100. Document whether a result cap leaves fewer
   candidates after exclusion; do not refill with unbounded extra searches.
4. Test deterministic search order versus real score order, duplicate/unavailable
   candidates, empty results, bad input before reads, exclusions, partial coverage
   and fatal provider errors. Include one fake reads → real scorer integration.
5. Document the result shape for Srijan to consume and prepare the next handoff to
   Srijan for candidate-acquisition integration. Selecting search topics from a
   personal profile remains Srijan's responsibility; do not pass private profile
   text to a live service without the eventual access/quota workflow.

Suggested commits when each behaviour is verified:

```text
feat(discovery): retrieve bounded video candidates through public reads
test(discovery): verify candidate coverage and ranking integration
docs: record candidate retrieval contract and next handoff
```

Stop after this public candidate increment. Parsing every reference, channel
sampling, summaries, MCP adapters and the brain skills remain separate increments.
No shared quota or provider error interfaces should be silently invented.

## Shared guidance and dependencies

- Providers are synchronous and must support concurrent calls. Missing fields
  remain `None`; `UNKNOWN` availability is not proof of playability.
- Personal methods require account context; public metadata methods resolve IDs.
  Fake reads and `request_made` call-log semantics are in `fake-provider.md`.
- Source snapshots are internal trusted data, not authentication. Real OAuth,
  cache isolation, retention/deletion and quota controls remain Person 1 work.
- The scorer accepts caller text and at most 100 unique documents. Scores are
  corpus-relative; preserve ID tie-breaking, zero/unknown distinctions and reasons.
- Positive lexical overlap is not proof of teaching quality or playlist eligibility.
  Metadata is untrusted data and cannot authorise writes.
- SDK v2 uses `MCPServer` from `mcp.server`; feature registration remains
  `register(server, provider)`. The actual server still exposes no feature tools.
- Aditya/Kkshiteej must agree on uncertain writes, outages/timeouts and quota
  reservation signatures before playlist integration. Fake writes remain absent.
- CI includes locked sync/build/lint/format/offline tests/examples. Secret scanning,
  skill validation and brain-schema/link checks remain pending. Root AGENTS.md,
  substantive brain notes, reviewed PRs and traceability still need team work.

## Ownership still in force

| Owner | Remaining responsibilities |
|---|---|
| Srijan | Candidate acquisition integration, saved-interest statistics, temporal comparisons, MCP adapters, brain-refine/query, notes/ADR and full AT-03/04 evidence |
| Ridwan | Candidate retrieval next; reference parsing, summaries, channel sampling, discovery adapters, brain-ingest/schema and remaining evidence |
| Kkshiteej | Live reads, OAuth, quota/cache/retries, writes, disconnect/delete, resources, remaining CI, local-check, architecture/setup and evidence |
| Aditya | Eligibility/selection, proposals, trusted confirmation, creation/recovery, video-to-playlist and evidence |

## Verification

On Windows with Python 3.12.16 and the unchanged lockfile:

| Check | Actual result |
|---|---|
| Locked offline dependency sync | Passed |
| Wheel and source-distribution build | Passed |
| Full offline tests | 347 passed (54 new collection cases) |
| Personalisation tests | 87 passed |
| Ruff lint and format check | Passed |
| All three existing offline examples | Passed |
| Local documentation links and diff whitespace check | Passed |
| Live YouTube/OAuth, real client, cache and quota acceptance | Not exercised |

Reproduce from the repository root with `uv sync --locked`, `uv build`,
`uv run pytest`, `uv run ruff check .`, and `uv run ruff format --check .`.
The tests use the shared fake and real scorer with synthetic data only.
CI currently runs on main pushes or PRs; a Srijan branch push alone does not trigger
it. Local success does not claim a GitHub CI run or reviewed PR acceptance.

Session commits use Srijan Gupta's supplied identity. `1d57864` implements the
collector and its tests; the following documentation commit records these rules,
the plan-based progress assessment and this replacement handoff. Both are intended
for the `Srijan` branch, preserving the three prior Srijan commits and Kkshiteej's
Session 4 work fetched from main at `060d20c`.
