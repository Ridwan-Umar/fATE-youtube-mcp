# Session 8 handoff to Kkshiteej

Aditya Mittal, Person 4 · 27 November 2026 · AI-assisted, awaiting human review.
The review branch `aditya/playlist-selection` starts at `main` commit `ddb137a`.
Previous handoffs remain in Git history.

## What is ready

The Python entry point `select_playlist(request, candidates)` returns a read-only
selection preview. Srijan and Ridwan can pass the `items` from bounded public
retrieval and keep the retrieval coverage alongside the preview. The selector
filters hard constraints, scores with Ridwan's real metadata scorer and returns
ordered IDs, individual durations, total and unused seconds, and reasons for
exclusions. A duration range can require skipping a higher-ranked video.
[Selection guide](playlists.md)

Run `uv run --locked python examples/preview_playlist_fixture.py` from the repository
root. The two 20-minute English lessons fill the 40-minute budget. The 25-minute
lesson is excluded. The preview exists in memory and grants no write authority.
[AT-05 integration test](../tests/playlists/test_discovery_integration.py)

## Kkshiteej's next bounded task

Aditya's upcoming creation workflow needs two facts from Person 1's infrastructure.
Can the complete operation fit the remaining budget before any creation-workflow
API calls, and what does the provider know after a write returns or times out?
The existing writer signatures return remote IDs on success. The shared fake
currently supports reads. [Provider interfaces](../src/youtube_mcp/providers/base.py)
and [fake provider guide](fake-provider.md)

1. Agree with Aditya on how a caller reserves the complete creation budget for one
   playlist and its ordered insertions. Document the account context, reservation
   lifetime, accounting after failure and refusal when the budget is insufficient.
   Actual method costs need verification before live use.
2. Document how each writer operation reports a known success with its remote ID,
   a definite failure and an uncertain outcome. Specify what read evidence can
   resolve a timeout and when manual inspection is required.
3. Exercise the agreed boundary against an offline fake. Record call counts for a
   refused reservation and a simulated timeout after a remote effect. The expected
   counts are zero provider calls for the refused workflow and one attempt for the
   uncertain operation. Keep all retries explicit.

Return the agreed signatures, an example of each outcome, the test commands and
the decisions that still need Aditya's input. Kkshiteej owns provider mechanics
and quota. Aditya owns confirmation, orchestration and recovery policy. Real-client
confirmation feasibility remains a joint integration question.

## Aditya's progress against the work distribution

Two of Person 4's seven numbered responsibilities are complete at the offline
module level, about 29% by responsibility count. The original seven-day schedule's
validation and selection deliverables (Days 2 and 3) are covered. Its Day 1
agreement on lifecycle, writer outcomes and trusted confirmation is still open.
The allocation gives no effort weights for these responsibilities.

| Person 4 responsibility | Evidence or remaining work |
|---|---|
| 1. Constraint validation | Complete for structured topic/seed, duration ranges, audio language and shared caps. [Tests](../tests/playlists/test_constraints.py) |
| 2. Eligibility and selection | Complete for supplied candidates, including exclusions, lexical relevance and feasible ranges. [Eligibility](../tests/playlists/test_eligibility.py) and [selection tests](../tests/playlists/test_selection.py) |
| 3. Proposal lifecycle | Preview data is ready. Saved ID/version, account, title, privacy, revision, cancellation and resources remain. |
| 4. Trusted confirmation | Client interaction, feasibility evidence and exact account/version binding remain. |
| 5. Creation orchestration | Access and eligibility rechecks, full-budget reservation and ordered writes remain. |
| 6. Progress and recovery | Operation progress, completed replay, partial failure and reconciliation remain. |
| 7. Product skill | `video-to-playlist`, its evaluations and end-to-end evidence remain. |

One of three sourced research notes has been drafted, alongside a separate AI-session
record. The shared `brain-ingest` workflow is pending. The confirmation ADR, MCP-level
AT-05/06 evidence, SK-5 evaluation and human review remain open.
[Research note](../brain/resources/playlist-audio-language.md) and [session record](../brain/projects/playlist-selection-session.md)

## Aditya's three-session plan

| Date | Work |
|---|---|
| 27 Nov · Session 1 · complete | Validate constraints, preview fixed candidates and verify the selection through shared discovery fixtures. |
| 28 Nov · Session 2 · planned | Implement account-scoped, private-by-default proposal storage, versioning, revision and cancellation. Exercise isolation and stale versions. Record the trusted-client feasibility decision with its sourced note and ADR. |
| 29 Nov · Session 3 · planned | Use agreed interfaces for confirmed creation, preflight, replay and partial/uncertain outcomes. Exercise MCP tools and the product skill, add recovery research and record actual acceptance results. Live verification depends on a suitable account and client. |

Ridwan retains discovery tools and knowledge ingestion. Srijan retains personal
analysis and its workflows. Infrastructure work beyond the contract above stays
with Kkshiteej.

## Verification on this branch

Use Python 3.12 and the checked-in lockfile. The local run used Python 3.12.13.

| Check | Result |
|---|---|
| Baseline and full offline suite | 450 passed on the starting commit. 505 passed after this increment, including 55 playlist tests. |
| AT-05 cross-module fixture | Shared fake search and metadata lookup, real ranking and exact 2,400-second preview. Selection made zero further provider calls. |
| Range selection | The committed small-set oracle checks 21 combinations of duration bounds and item limits against exhaustive subsets. |
| Ruff | Repository lint and formatting passed. |
| Environment and packaging | Locked offline sync passed. Both the source distribution and wheel built successfully offline. |
| Examples | All five offline examples ran successfully. |
| Documentation | Local Markdown and vault links resolved. The README points to the single current handoff. |

Reproduce with `uv sync --locked`, `uv run --locked pytest`, `uv run --locked ruff check .`,
`uv run --locked ruff format --check .` and `uv build`. The current CI workflow runs
on pull requests and pushes to `main`. Hosted review, live YouTube/OAuth and an
end-to-end MCP playlist demonstration remain outstanding.
