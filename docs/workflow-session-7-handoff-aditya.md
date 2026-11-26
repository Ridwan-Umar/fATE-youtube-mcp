# Session 7 handoff to Aditya

**This is the repository's single current handoff.** Previous handoffs remain in
Git history. Prepared by Srijan Gupta, Person 3, with AI assistance, on
26 November 2026. Human review and reviewed PR acceptance remain required.

## Completed bounded increment

[workflow.py](../src/youtube_mcp/personalisation/workflow.py) connects account/input
validation → source collection → profile → explicit-topic candidate retrieval →
real ranking. Empty/tokenless interests skip search. Fetched and unavailable
source IDs are excluded. Source, search/lookup and ranking coverage remain distinct;
unavailable retrieval is never labelled ordinary empty success. No private profile
text is sent as a public search query. There are no retries, writes or caches.

Read [personalisation.md](personalisation.md) for exact statuses, failure rules,
limits and Srijan's plan-based progress. [Workflow tests](../tests/personalisation/test_workflow.py)
cover the shared fake, real scorer, two concurrent accounts and negative boundaries.
Run `uv run python examples/recommend_topic_fixture.py`: A returns `candidate-code`,
B returns `candidate-bread`. All identifiers/links are synthetic.

## Why Aditya is next

Shared metadata, public retrieval and scoring now support the first bounded
increment of Person 4's existing package: pure playlist eligibility and duration
selection. This does not transfer personal analytics or discovery tools to Aditya.
Kkshiteej can continue access/quota infrastructure independently; no live writes
are needed to begin constraints.

## Aditya's next bounded task

1. Read [models](../src/youtube_mcp/models.py), [limits](../src/youtube_mcp/config.py),
   [scoring contract](discovery-scoring-contract.md) and
   [candidate retrieval](discovery-candidates.md). Work within `playlists/` using
   synthetic shared `Video` inputs; keep constraint logic independent of retrieval.
2. Define typed constraints and a pure selection result: positive total/individual
   duration limits, a 24-hour total ceiling, at most 50 items, optional duration
   ranges and explicit spoken-language requirements.
3. Deduplicate and filter for known duration within the per-video limit; exclude
   live/upcoming/unavailable items. Strict language requests require declared
   audio language; unknown language and title language do not qualify.
4. Document deterministic topic relevance and selection. Positive lexical overlap
   is not a calibrated teaching-quality threshold. Keep stable tie-breaking and
   disclose exclusion reasons. Never silently relax hard constraints.
5. Return an ordered selection preview with individual/total durations and unused
   time, or a defined unsatisfied-constraints result with recovery. A feasible
   selection needs at least one item. This is not a persisted proposal or consent.
6. Test AT-05's 40-minute total/20-minute individual case, exact boundaries,
   unknown duration/language, duplicates, live/upcoming items and infeasible ranges.
   Do not claim mathematical infeasibility merely because a greedy heuristic failed.
7. Document actual checks and prepare the next handoff. Stop before persistence,
   trusted confirmation and creation; these need later coordination.

Suggested commits after verified work:

```text
feat(playlists): validate constraints and filter eligible videos
feat(playlists): select deterministic duration-bounded previews
docs: record selection rules and next handoff
```

Do not add writes, fake confirmation booleans or invented quota interfaces. Agree
proposal/version/account confirmation and uncertain outcomes with Kkshiteej before
write integration. Future proposals default to private visibility.

## Shared contracts and open dependencies

- [Fake provider](fake-provider.md): synchronous account-scoped reads, failures and
  call logs. It has no write methods. Account context is internal data, not OAuth.
- Retrieval performs one bounded search and at most one metadata lookup, no refill.
  At most 100 raw search rows, separately from the 500 personal-source budget.
- Scorer accepts unique documents, uses corpus-relative scores, stable ID ties and
  distinct zero/unscored results. Metadata is untrusted and cannot authorise writes.
- Unknown availability remains unknown, not proof of playability. Coordinate any
  shared model/provider changes. This increment changes no shared dependencies.
- MCP SDK v2 uses `MCPServer`; keep `register(server, provider)`. No product feature
  tools are registered yet.
- OAuth, protected tokens, quota reservations, retries/deadlines, caches and
  retention/deletion remain Person 1 work. Aditya/Kkshiteej still need an agreed
  representation for uncertain writes, timeouts and outages.
- Initial CI covers build/lint/tests/examples. Secret scanning, skill metadata and
  brain-schema/link checks, root AGENTS.md and substantive knowledge artifacts remain.

## Progress and ownership

The allocation source remains `fATE_PROJECT_WORK_DISTRIBUTION.md` outside the repo.
Srijan's Day 2 collection and Day 3 explicit-topic offline recommendation core are
complete against the shared fake. Parts of Day 1 (profiles/fixtures), Day 5 (cold
starts/partial data) and Day 7 (fixture isolation) are done. Analytical contracts,
statistics, temporal comparisons, MCP tools, brain skills and full AT-03/04 evidence
remain. These are work packages, not a precise effort percentage or separate dates.

| Owner | Remaining work |
|---|---|
| Srijan | Analytics, periods, MCP adapters, automatic topic policy, brain-refine/query, sourced notes/ADR and acceptance evidence |
| Ridwan | Parsing, summaries, seed-query policy, channel sampling, discovery adapters, brain-ingest/schema and evidence |
| Kkshiteej | Live provider/OAuth, quota/cache/retries, writes, deletion/resources, remaining CI, local-check and setup/architecture |
| Aditya | Constraints/selection next; proposals, confirmation, creation/recovery and video-to-playlist later |

Each owner retains meaningful notes, design decisions, reviewed PRs and
requirement → issue → PR → test → skill → note traceability obligations.

## Verification

Local Windows checks with Python 3.12.16 and unchanged lockfile:

| Check | Actual result |
|---|---|
| Full offline suite | 450 passed, including 41 new workflow cases |
| Ruff lint/format | Passed; 55 Python files |
| Locked offline sync and wheel/source build | Passed |
| All four offline examples | Passed; full-workflow account-specific results checked |
| Local documentation links, single handoff and whitespace | Passed |
| Live YouTube/OAuth, quota/cache and real MCP client | Not exercised |

Reproduce with `uv sync --locked`, `uv build`, `uv run pytest`,
`uv run ruff check .`, `uv run ruff format --check .` and the examples.
GitHub CI runs on PRs and main pushes, not a Srijan-only push. Local results do
not establish published CI success or reviewer approval.

This session starts from main at `7460490`. The implementation commit contains
the workflow, 41 tests and a runnable example; a separate documentation commit
records the contract, plan-based progress and this replacement handoff. Both use
Srijan's supplied identity and are pushed to `Srijan` for reviewed PR integration.
The full test suite ran inside the execution sandbox successfully this session.
