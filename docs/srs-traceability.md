# SRS traceability and completion audit

**4 December checkpoint.** Main includes the read-only OAuth demonstration and
cross-process quota reservations through merge `b8303be`.
The [Person 2 final review](person-2-submission.md) records 301 passing discovery
tests, current demo outputs and 100/100 ranking runs under two seconds on an
identified **16 GB** machine. Ridwan has reported TA approval to use that machine;
[NFR-P1 is met under the approved hardware exception](evidence/reference-hardware-approval.md).
Human review and selected-client acceptance remain open. This addendum does not assert completion
of other owners' live tasks or a human review of their commits.

- **Date:** 2 December 2026
- **Source:** *Software Requirements Specification — YouTube Video Intelligence MCP Server*,
  version 1.0 (Kkshiteej N. Tiwari, Ridwan Umar, Aditya Mittal, Srijan Gupta). Every section
  was checked against the repository.
- **Prepared by:** Kkshiteej, with an AI coding assistant. Each owner should confirm their
  rows (SRS 6.2: human review of AI work).

**Status key.** **Done**: implemented, with automated evidence, live where it says so.
**Offline**: implemented and tested with fixtures; the live or client part has not been run.
**Open**: needs a person, a credential or a client (owner named).

## Summary

All five features, all limits and error categories, NFR-P2, NFR-SA1/SA2, NFR-S2, NFR-Q1/Q2,
TQ-1, TQ-2, TQ-4, TQ-6, TQ-8, SK-1, SK-4 and the CI rules are implemented and tested.
Nothing in the SRS is missing as code. **What keeps the SRS from being complete** are
items that need live access, people or a client:

1. **Live demonstrations.** Public discovery and both personal tools have live
   stdio evidence. The team still needs to demonstrate the workflows in its selected
   client, exercise consent denial, refresh and disconnect, and confirm the exact
   playlist proposal before a live private write. [Read-only OAuth run](evidence/live-oauth-2026-12-04.md)
2. **Selected client to record in the setup guide** (2.4, NFR-Q3). NFR-P1 now
   passes using the approved 16 GB reference machine and unchanged timing thresholds.
3. **Process artifacts**: GitHub Issues links (SE-5), stage reviews (SB-2), human
   evaluators on the skill records (SK-6, TQ-7), review evidence (SB-5) and a
   release tag after Stage 4 acceptance.

## Functional requirements (Section 4)

| ID | Requirement | Evidence | Status |
|---|---|---|---|
| FR-1.1–1.5, AT-01 | Video URLs/IDs, bounded candidates, TF-IDF ranking with reasons, deterministic ties, missing tags, IDs/links/durations/counts | `tests/discovery/test_video_workflows.py`, `test_video_tools.py`, `test_references.py`; [live](evidence/live-public-2026-12-02.md) | **Done** (live, public) |
| FR-2.1–2.4, AT-02 | Channel ID/@handle/URL forms, sampled uploads, seed exclusion, missing data | `test_channel_references.py`, `test_channels.py`, `test_channel_tools.py`; [live](evidence/live-public-2026-12-02.md) | **Done** (live, public) |
| FR-3.1–3.5, AT-03 | Three sources, account isolation, coverage, reasons, exclusion of fetched items, cold start | [Person 3 evidence](evidence/srijan-personalisation.md), `tests/personalisation/` | **Live** over stdio, 4 Dec ([live OAuth](evidence/live-oauth-2026-12-04.md)); Srijan to confirm AT-03 criteria |
| FR-4.1–4.6, AT-04 | Unique-video ranking, median and duration bins, denominators, timestamps, non-overlapping periods, no invented history | same; `periods.py` discloses removed items | **Live** over stdio, 4 Dec ([live OAuth](evidence/live-oauth-2026-12-04.md)); period comparison not run live |
| FR-5.1–5.4, AT-05 | Constraint validation, 24 h / 50 items, known durations, declared language, no silent relaxation | `tests/playlists/test_constraints.py`, `test_eligibility.py`, `test_selection.py` | **Done** (offline by nature) |
| FR-5.5, FR-5.6 | Exact proposal shown before any write; verified human confirmation tied to account and version | MCP elicitation in `playlists/tools.py`; `test_tools.py`; ADR-004 | **Offline**; real-client dialog check open (Aditya, Kkshiteej) |
| FR-5.7 | Scope, **channel**, eligibility and full budget checked before creation calls | Write-scope preflight; `get_own_channel` preflight (added 2 Dec); `test_insufficient_full_plan_makes_zero_provider_calls` | **Offline** |
| FR-5.8–5.10, AT-06 | One playlist, ordered inserts, replay, partial/uncertain recovery, link/count/runtime/constraints | `tests/playlists/test_creation.py`, [evaluation](video-to-playlist-evaluation.md) | **Offline**; live write open |

## Interfaces (Section 3) and constraints (2.4–2.7)

| Item | Evidence | Status |
|---|---|---|
| 3.1 Preview fields (title, account, privacy, ordered videos, durations, total, language, unused time); private by default | `PlaylistProposal`, `selection.py` (`unused_seconds`) | **Done** |
| 3.3 All seven tools with typed schemas; invalid input rejected before provider access | `server.py` registrars; invalid-input tests make zero calls | **Done**. `create_playlist` is registered only with `YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true` |
| 3.3 Resources: guide, quota, account proposals, skill listing | `resources.py`, `tests/test_resources.py` | **Done** |
| 3.3 Provider API methods | `providers/youtube.py`; [provider doc](youtube-provider.md) | **Done**; public methods verified live |
| 3.4 stdout protocol only; limits 20/100/500/50; 11 error categories | `config.py`, `errors.py`, `test_server.py` | **Done** |
| 2.4 Reference hardware; setup guide records client, OS and versions | [Approved 16 GB substitution](evidence/reference-hardware-approval.md); [setup](setup.md#tested-environment-srs-24-appendix-c) | Hardware recorded and accepted under reported TA approval; selected-client record remains **Open** |
| 2.5 Official API only, metadata similarity, quota, minimum scopes, 7-day re-authorisation, channel and confirmation | provider, auth, quota; `test_auth.py` | **Done** offline; 7-day expiry not observed live |
| 2.6 Setup, OAuth, usage and troubleshooting docs; developer docs; **changelog** | `docs/`; [CHANGELOG](../CHANGELOG.md) (added 2 Dec) | **Done** |

## Nonfunctional requirements (Section 5)

| ID | Evidence | Status |
|---|---|---|
| NFR-P1 | [4 December measurements](evidence/ridwan-performance-2026-12-04.json): validation/quota p95 0.0000415 s, 100/100 ≤ 0.5 s; 100-candidate ranking p95 0.006187 s, 100/100 ≤ 2 s | **Done under the [TA-approved 16 GB exception](evidence/reference-hardware-approval.md)**, reported by Ridwan; five warm-ups and one request at a time |
| NFR-P2 | `config.py`: 10 s attempt timeout, 2 safe-read retries, 60 s deadline; `test_reliability.py`; account-scoped cache | **Done** |
| NFR-SA1 | `test_metadata_instructions_cannot_bypass_human_confirmation` (added 2 Dec), `test_metadata_instructions_leave_preview_constraints_intact` | **Done** |
| NFR-SA2 | Summary limitations text (seen live); partial status never "completed" | **Done** |
| NFR-S1 | `auth.py` scopes; `TokenStore` refuses Git trees; denied/expired/revoked/scope tests; secret scan | Live consent, refresh, revocation and verified disconnect **done** 4 Dec; live denial open (covered offline) |
| NFR-S2 | Reference parsers; account-isolation tests; the approval flag is not a tool argument | **Done**. Escaping of displayed metadata is left to the client; JSON output carries it as data |
| NFR-S3 | Verified disconnect deletion (`test_disconnect.py`); 24 h cache retention (≤ 30 days); `logout` now states that YouTube data is not deleted (added 2 Dec) | **Done** |
| NFR-Q1 | Negative tests return defined errors; recovery after a failed read (`test_fake_failures.py`) | **Done** |
| NFR-Q2 | Layer separation (ADR-001); CI without live access | **Done** |
| NFR-Q3 | Codex cloned `b8303be` into a fresh directory on Windows 11, installed all 64 locked packages and passed all nine offline local-check steps with Python 3.12.16 | Clean setup verified by automation. A teammate's independent setup confirmation remains open |
| 5.5 Business rules | Reserve before first call, concurrency-safe ledger, separate search ledger | **Done**. Live use under the Developer Policies has been reviewed only in brain notes |

## Skills (6.1), Second Brain and engineering (6.2)

| ID | Evidence | Status |
|---|---|---|
| SK-1 brain-ingest | [evidence](evidence/ridwan-ingestion.md): 10 sourced notes, failure cases | **Done**; teammate review pending |
| SK-2 brain-refine | [Person 3 evidence](evidence/srijan-personalisation.md) | **Done** offline |
| SK-3 brain-query | same | **Offline**; live in-client demonstration open (Srijan) |
| SK-4 local-check | Live run PASS, 2 Dec; forced-failure tests in `test_local_check.py` | **Done** |
| SK-5 video-to-playlist | [evaluation](video-to-playlist-evaluation.md) | **Offline**; end-to-end Stage 4 run open (Aditya) |
| SK-6 / TQ-7 evaluation records | [Stage-by-stage evaluation index](#stage-review-and-skill-evidence) | Human evaluator sign-off and evidence of review at each submission remain open |
| SKILL.md structure; each skill cites a note | `check_repository.py --strict` PASS | **Done** |
| SB-1, SB-3, SB-4, SB-6 | wikilinks; ADRs and skills cite notes; `AGENTS.md`; notes by all four members | **Done** |
| SB-2 stage reviews | [Team retrospective](#stage-review-and-skill-evidence) and [Person 2 review](person-2-submission.md) | Owners still need to confirm the retrospective and original submission dates |
| SB-5 / SE-5 reviewed PRs and issue links | Git history includes merges through PR #19 | Issue links and human review evidence remain open |
| SE-1, SE-3, SE-4, SE-6, SE-7 | this SRS; `docs/adr/`; work distribution; provider interface; tool and resource docs | **Done** |
| SE-2 UML/ER diagrams | [architecture](architecture.md#uml-and-er-diagrams-se-2): class, ER and sequence diagrams (added 2 Dec) | **Done** |
| CI rules (build, lint, tests, secret scan, skill and brain validation) | `.github/workflows/ci.yml` | **Done** |
| Release tags | `v1.0.0` on `07f76e9` (merge of PR #21), 4 Dec | **Done** for the submission; human acceptance items below remain open |

## Verification plan (6.3)

| ID | Evidence | Status |
|---|---|---|
| TQ-1 | 1,045 passed on clean main. With the reclaimed-lease regression, 1,046 passed and five live tests skipped. [Final local check](evidence/srijan-final-local-check.md) | **Done** offline |
| TQ-2 | `test_youtube_provider.py` (scripted Google client), `test_fake_integration.py`, playlist/discovery integration | **Done** |
| TQ-3 | MCP-driven tests for FR-1–FR-5 and recorded live stdio runs for FR-1–FR-4 | **Done** offline. FR-5 live confirmation and write remain open |
| TQ-4 | malformed IDs, private/deleted videos, missing tags, `quotaExceeded`, `youtubeSignupRequired` (now also the channel preflight), expired tokens, rate limiting | **Done** |
| TQ-5 | CI on fixtures; scheduled [live workflow](../.github/workflows/live.yml) capped at 40 units / 3 searches | **Done** locally. Add the `YOUTUBE_API_KEY` repository secret; the SRS also wants an authorised test account for live tests |
| TQ-6 | Per-request cost table; zero-call refusal tests | **Done** |
| TQ-8 | [Defect log](defect-log.md) with regression tests (added 2 Dec) | **Done** |
| Security tests | scopes, secrets, input validation, prompt injection, isolation, no real data, deletion | **Done** offline |
| AT-07 | provider pagination, caching, conversion, all TQ-4 cases | **Done** |
| AT-08 | zero-call over-budget refusal, concurrent reservations, retries within budget | **Done** |
| AT-09 | security rows above | **Done** offline |
| AT-10 | skill evaluations, NFR measurements, stage artifacts | **Open**: stage reviews and evaluator sign-off; NFR-P1 met under approved hardware exception |

## Stage deliverables (6.5)

### Stage review and skill evidence

Codex compiled this retrospective on 4 December from the linked runs. The team
still needs to confirm what it reviewed at each original submission.

| Stage | Skill due and observed outcome | What failed or remains, and what to change |
|---|---|---|
| 1 Requirements | SK-1 produced ten sourced notes with an input ledger. [Ingestion evaluation](evidence/ridwan-ingestion.md) | Ingestion arrived after initial development. Keep the actual intake dates and review the ledger at the milestone. |
| 2 Design | SK-2 repaired a misplaced note, duplicates and a broken link. SK-3 answered a sourced question and identified a missing measurement. SK-4 has success and forced-failure cases. [Knowledge skills](evidence/srijan-personalisation.md) · [Local checks](evidence/kkshiteej-acceptance.md) | The vault index omitted two notes during evaluation. The repaired index now lists both. Include index validation in the design review. |
| 3 Testing and CI | SK-5 exercised preview, decline, partial creation and recovery with fixtures. [Playlist evaluation](video-to-playlist-evaluation.md) | Live discovery exposed a narrow search query and noisy explanations. Keep the regression tests linked in the [defect log](defect-log.md). |
| 4 Review | SK-3, SK-4 and SK-5 are due for demonstration. Public and personal reads have live stdio evidence. [Public run](evidence/live-public-2026-12-02.md) · [Personal run](evidence/live-oauth-2026-12-04.md) | Record the client/version, demonstrate the skills and verify the exact approval display before the private playlist write. Record the human evaluator and the release tag after acceptance. |

| Stage | Status |
|---|---|
| 1 Requirements | Done |
| 2 Design | Done (diagrams added 2 Dec) |
| 3 Testing and CI | Automated checks and retrospective recorded. Team review confirmation remains open. |
| 4 Review | **Open**: live demo of all FRs in a client; video-to-playlist, local-check and brain-query live; trace one requirement end to end; release tag |

## Requirement → issue → PR → test → skill → note (6.4)

| Requirement | PR | Test | Skill | Brain note |
|---|---|---|---|---|
| FR-1 | #2, #7 | AT-01 | SK-5 | [[video-discovery-session]], [[metadata-ranking-interpretation]] |
| FR-2 | #9 | AT-02 | SK-4 | [[channel-discovery-session]], [[channel-references-and-sampling]] |
| FR-3 | #3, #11 | AT-03 | SK-4 | [[personalisation-session]], [[personal-profile-weighting]] |
| FR-4 | #11 | AT-04 | SK-3/4 | [[saved-video-statistics]], [[playlist-addition-evidence]] |
| FR-5 | #4, #5, #6, #10 | AT-05/06 | SK-5 | [[mcp-human-confirmation]], [[playlist-write-reconciliation]] |
| Interfaces, NFR-P, NFR-S | #8 | AT-07/08/09 | SK-4 | [[mcp-stdio-provider-boundary]], [[youtube-quota-and-cache-policy]], [[oauth-scopes-and-revocation]] |
| Session 20 changes | Main commits `ca6b2d9`, `acd5f81`, `c09fce6`, `c26171e`, `a74f7ac` | AT-06/07/09, TQ-5 | SK-4/5 | [[live-integration-session]] |

Issue links are still to be added by each owner.

For the Stage 4 walkthrough, trace FR-4.4 from the [playlist addition note](../brain/resources/playlist-addition-evidence.md)
through [ADR-003](adr/003-personal-interest-model.md) to [the period comparison](../src/youtube_mcp/personalisation/periods.py).
Run `uv run --locked pytest tests/personalisation/test_personal_tools.py::test_hand_calculated_report`.
The January fixture contributes one distinct video and February contributes two, giving a change of +1.
The 4 December personalisation rerun passed all 158 tests, including this assertion.
