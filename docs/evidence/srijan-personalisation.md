# Srijan • FR-3, FR-4 and knowledge-skill evidence

30 November 2026 · Session 18 · branch `Srijan` from main `a2f861c`. Implementation and offline evaluation by Codex for Srijan. Human evaluation, reviewed PR and live acceptance pending.

| Requirement and assigned task | Input and expected result | Actual offline result |
|---|---|---|
| FR-3.1–3.5 / AT-03 • collect, profile, recommend | Two isolated synthetic accounts, overlapping saves, unavailable sources and mixed candidates. Python and bread profiles should rank different videos with reasons. | Passed through the shared fake and real scorer. The MCP returned `code` for A and `bread` for B with matched terms. The same cache used for A/B/A returned duration medians 1200.5 / 12 / 1200.5 seconds with two underlying likes reads. |
| FR-3 cold starts and access | Denied/revoked/expired/missing accounts, insufficient scope, blank interests, unfamiliar words and a vocabulary tie | Guards returned errors with zero provider reads. Empty/unrecognised profiles made zero searches. The tie selected `cooking`; explicit topics took precedence. |
| FR-4.1–4.3 / AT-04 • saved-video statistics | Seven unique videos, six known lengths, one unknown. Channel counts 4/2/1. Known category counts 5/1 and one unknown. | Matched all manual counts. Median 1200.5 seconds. Four bins 1/2/2/1. Seventeen raw collection rows included duplicates, refs and one unavailable ID. One unique subscription reported separately. |
| FR-4.4–4.6 / AT-04 • periods | January and February in UTC. January has v1 twice, February has v1 and v2. A distinct row is dated exactly at March 1, one is undated. | Observed counts 1 and 2, delta +1. Five dated eligible rows across the snapshot, one undated. The scripted YouTube provider used playlist addition time even when video publication dates differed. Missing support suppressed the delta. Reversed, overlapping, empty and timezone-naive periods caused zero calls. |
| Integration • access, quotas and registration | Insufficient search or unit budget, cached reads, default runtime and a separate stdio fixture server | Both MCP tools are registered by the configured server. Refusal releases reservations before provider access. The synthetic stdio client called both tools and checked the returned recommendation, median and period delta. |

Run `uv run --locked pytest tests/personalisation` and `uv run --locked python examples/personal_tools_stdio.py`. The [MCP fixtures and manual assertions](../../tests/personalisation/test_personal_tools.py), [existing recommendation tests](../../tests/personalisation/test_workflow.py) and [stdio example](../../examples/personal_tools_stdio.py) exercise the implemented paths. The [decision record](../adr/003-personal-interest-model.md) links the underlying research.

## Knowledge-skill evaluations

A separate Codex evaluator received the skills, an isolated synthetic five-file vault for refinement, and the project vault for querying. It had no expected answers and made no changes to the project vault.

| Scenario | Actual output | Result |
|---|---|---|
| SK-2 • misplaced research, duplicate and broken relative index link | Moved the research note from `projects/` to `resources/playlist-addition-evidence.md`. Merged `inbox/playlist-dates-pilot.md`, carried forward the pilot author's 28 November claim, all three source URLs and six requirement IDs. Flagged the missing pilot field mapping for review. Repaired the index and recorded one dated log entry. | Pass. The brain checker initially reported two errors, including a BOM obscuring the pilot frontmatter. After refinement it examined four files with zero errors or warnings. A second pass preserved all four paths and SHA-256 hashes. |
| SK-3 • “Which timestamp dates a playlist addition, and how is the same video counted across periods?” | The current playlist item's `snippet.publishedAt` maps to `PlaylistItem.added_at`. Count an eligible ID once within each interval. An ID observed in both intervals counts once in each. | Pass. The answer traced the [note](../../brain/resources/playlist-addition-evidence.md) to the [provider mapping](../../src/youtube_mcp/providers/youtube.py) and [comparison](../../src/youtube_mcp/personalisation/periods.py). |
| SK-3 • “How many minutes did synthetic account A actually watch in January?” | Unknown. The fixture supplies saved-video membership and a collection timestamp. A dated viewing-duration measure would be needed to answer. | Pass. The answer cited the [fixture](../../tests/fixtures/personalisation/accounts.json) and [metric note](../../brain/resources/saved-video-statistics.md). |

The evaluator found both research notes by vault search while their index entries were missing. This session added the entries and revalidated the index. The tests establish offline skill behaviour. Stage 4 still requires the selected client to demonstrate `brain-query`.

## Reproduction and results

Implementation commit `558c368` on `Srijan`. Python 3.12.16 on Windows. On 30 November 2026 the full locked local check passed sync, build, lint, format, 1,012 tests, repository checks, all nine examples, and both startup/stdio checks. The personalisation subset passed 158 tests. The optional live step was skipped. Both owned skills passed the skill creator's validator. The project strict validator reports one outstanding error for Person 2's missing ingestion skill.

## Acceptance still open

The personal tools reached main in [PR #11](https://github.com/Ridwan-Umar/fATE-youtube-mcp/pull/11). On 4 December the live read-only stdio run returned five recommendations and a partial analysis covering 59 distinct saved videos. All three sources reached collection limits. [Redacted OAuth evidence](live-oauth-2026-12-04.md)

On 4 December Codex exercised SK-3 in the IDE against the current vault. For the question “What change can we report when January contains an eligible addition and February contains none?”, the expected and observed answer was `insufficient_history` with a null change. The query traced the timestamp through the provider and checked the condition in `compare_periods`. For “How many minutes did the user watch?”, the expected and observed answer was unknown. Saved durations and playlist additions cannot establish time watched. Both cases passed this evaluator's check. [Timestamp note](../../brain/resources/playlist-addition-evidence.md) · [Period implementation](../../src/youtube_mcp/personalisation/periods.py) · [Metric note](../../brain/resources/saved-video-statistics.md)

The selected-client demonstration still needs to show both tools, period coverage and `brain-query`. Record its client version, timing, human evaluator and published CI result when available.
