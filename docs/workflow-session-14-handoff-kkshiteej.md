# Current team handoff — Session 20

**2 December 2026 · Kkshiteej → everyone for final acceptance.** This remains the one
current handoff; its historical filename preserves existing links.

## Session 20 checkpoint (uncommitted working tree on `main`)

Nothing from this session has been committed, pushed or reviewed yet. Create a branch,
review the diff and open a PR before anyone builds on it.

- **Channel-eligibility preflight (Aditya's item 2, done with the provider owner).**
  `PersonalReader.get_own_channel` (`channels.list mine=true`, 1 unit, never cached) raises
  `channel_required` when the account has no channel. `PlaylistCreationService.create` and
  `resume` call it first inside their reservations, so an ineligible account reaches no
  write and leaves no progress record. `FakeAccount(has_channel=False)` simulates the case.
  Tests are listed in the [playlist evaluation](video-to-playlist-evaluation.md).
- **First live YouTube requests** (public reads, API key only): summary, FR-1 and FR-2
  through the stdio server, negative IDs, and a full `local-check` including its live step.
  See the [live evidence](evidence/live-public-2026-12-02.md).
- **Two live-only defects fixed in Ridwan's area:** the channel search query was too narrow,
  so 1 candidate was ranked where 4 were available; and match reasons listed timestamp
  digits and function words. Scores are unchanged. Ridwan should review
  `channel_search_query` and the explanation ordering.
- **TQ-5:** a scheduled [live workflow](../.github/workflows/live.yml) and `tests/live/`.
  The tests skip unless `YOUTUBE_MCP_LIVE_TESTS=1`, and each run is capped at 40 units and
  3 search calls. Add the `YOUTUBE_API_KEY` repository secret to activate it.
- CI now runs all nine examples. A prompt-injection test shows metadata cannot bypass
  confirmation. The [SRS traceability matrix](srs-traceability.md) covers FR, TQ, AT, SK,
  security and API constraints.

Verified on Windows / Python 3.12.13: full `local-check` PASS (1,031 passed, 5 live tests
skipped offline, 9 examples, stdio server, fixture tool and **live** tool). The live suite:
5 passed. Repository validators show no errors.

## Remaining work (needs people, credentials or a client)

1. **Aditya + Kkshiteej — client confirmation.** In the chosen MCP client, check that the
   elicitation dialog shows the exact account, title, privacy, ordered items and constraints.
   Exercise approve, decline and cancel. Only then set `YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true`
   for one explicitly approved private playlist, and record the result and any recovery.
2. **Kkshiteej + Srijan — OAuth.** Create a Google Cloud OAuth "Desktop app" client in Testing
   mode, then run `youtube-mcp-auth login <name>` with a test user. Run `recommend_videos`
   and `analyse_engagement`, try `get_own_channel` on accounts with and without a channel,
   and record redacted coverage. Also check refresh, revocation and `disconnect`.
3. **Ridwan — reference hardware.** Run `scripts/benchmark_discovery.py` and
   `pytest -m live tests/live` on the 8 GB machine. Review the two discovery fixes.
4. **Srijan — `brain-query`** demonstrated visibly in the chosen client.
5. **Everyone.** Confirm your rows in the [SRS completion audit](srs-traceability.md), which
   was checked against SRS v1.0 on 2 December. Still to do: stage reviews (SB-2), issue
   links (SE-5), human evaluators on the skill records (SK-6), review and merge of this
   session's changes, the Stage 4 demonstration and a release tag.

## Session 19 final-acceptance plan (still applies to the items above)

| Owner | Concrete remaining task |
|---|---|
| Kkshiteej | Review shared changes, run combined checks from a clean checkout, verify configured OAuth/read-only access and the chosen client, and collect CI/PR evidence. Preserve the documented single-server-per-data-directory restriction unless cross-process quota safety is actually implemented and tested. |
| Aditya | Demonstrate confirmed playlist creation and accurate partial/uncertain recovery reporting where authorised. Finish channel eligibility and client-confirmation evidence; disclose any gate that still blocks live writes. |
| Ridwan | Review the new ingestion sources with a teammate; demonstrate public video/channel discovery in the chosen client and verify performance on the specified reference hardware. Link the final PR/CI evidence. |
| Srijan | Demonstrate recommendations, saved-interest analytics and `brain-query` in the chosen client. Record source coverage, missing-history behaviour and the remaining human review evidence. |
| Everyone | Review SRS-to-evidence traceability, agree the demo sequence and document any unverified requirements. Each person supplies evidence for their own portion. |

The two days describe the remaining work sequence, not a newly assumed submission
date. Members can work in parallel within their ownership boundaries.

## Session 19 verification (historical)

On Windows / Python 3.12.16, the full locked offline `local-check` passed environment
setup, build, lint, formatting, **1,012 tests**, repository checks, **nine examples**,
resource-only startup and the synthetic summary tool over stdio. Both server
processes exited cleanly. The live tool step was skipped.
[Recorded local-check output](evidence/ridwan-ingestion-local-check.md).

Strict validation passes all **five skills**, brain metadata/links, ADR citations
and secret checks. Ten new ingestion notes are mapped to actual source inputs.
Duplicate, missing-provenance, unreadable-source, conflicting-content and broken-link
evaluations are documented; synthetic outputs are excluded from the count.

**Important:** offline checks and mergeability do not prove final live acceptance.
Keep interface changes coordinated, pull reviewed main before starting a branch,
and run the combined checks after integration. The full Person 2 assignment is
estimated at **90–95% complete**; review, live/reference-hardware evidence and the
shared demonstration remain. Other owners' previous evidence remains in place:
[Person 1](evidence/kkshiteej-acceptance.md),
[Person 3](evidence/srijan-personalisation.md),
[playlist workflow](video-to-playlist-evaluation.md).
