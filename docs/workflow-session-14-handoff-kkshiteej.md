# Current team handoff — Session 16 and final two-day plan

Ridwan, Person 2 → team; Kkshiteej reviews shared integration · 29 November 2026.
AI-assisted work; human review and live verification pending. This remains the single
current handoff; its filename is retained so existing links keep working.

## Delivery and current baseline

- Latest pulled main: `8f1406d`, including merged Session 14 video discovery and Session 15
  infrastructure. The earlier video-discovery PR is already merged.
- Feature branch: `ridwan/channel-discovery`, based on that main. Session 16 adds channel
  ID/handle/URL parsing, bounded description/upload similarity and `find_similar_channels`.
- No shared model, error, provider or configuration signatures changed. Review the small
  `server.py` registration change and the new CI example alongside the discovery module.
- Delivery uses `ridwan/channel-discovery`. Open a PR with base `main`, obtain teammate
  review and wait for CI before merging. Pushing the feature branch alone does not update main.
  Teammates should update dependent branches after that merge.

## What Ridwan completed in Session 16

- Equivalent channel references resolve to a canonical ID; unsupported legacy URLs ask
  for a handle/ID. Local parsing never fetches an arbitrary URL.
- Descriptions plus bounded upload metadata feed the existing TF-IDF scorer. Seed and
  duplicate channels are excluded; positive matches have canonical-ID ties and reasons.
- Default: 20 candidates, 3 upload rows per channel including the seed (at most 63 rows).
  All configurations must satisfy the shared 100-video cap. Missing/unavailable samples
  are disclosed and never refilled; names/popularity are not scoring evidence.
- Whole-plan unit/search reservations precede any read, including handle resolution.
  A request-local deadline checks remaining time before/after reads and scoring.
- Read-only MCP tool, fake-provider and scripted real-provider tests, synthetic CI example,
  [contract](channel-discovery.md), [ADR-006](adr/006-channel-discovery.md), two sourced notes
  and [Person 2 evidence](evidence/ridwan-discovery.md).

These are offline results, not proof of live API/client behaviour. Research notes are not
proof that `brain-ingest` has been implemented or evaluated.

## Work now — all four people in parallel

Only two working days remain under the team's stated deadline. Nobody needs a personal
handoff to continue assigned work. Kkshiteej coordinates shared runtime/CI changes as part
of Person 1 ownership; this does not appoint a project leader. Days below refer to the
remaining work windows, not an assumed calendar deadline.

| Person | Next work / Day 1 priority | Day 2 completion and evidence |
|---|---|---|
| **1 — Kkshiteej** | Review channel-tool registration and quota/deadline use. Support Aditya in selecting/verifying the MCP confirmation UI. Review playlist creation/recovery preflight reads with Aditya. Coordinate remaining adapters and shared edits. | Finish live OAuth/client and infrastructure acceptance checks; document remaining quota limits. Run integrated local-check/CI, clean-checkout setup and final validators. |
| **2 — Ridwan** | Deliver/review/merge this channel-discovery increment. Start `brain-ingest`, its note template and actual sourced ingestion outputs/evaluations; channel implementation no longer needs to be started from scratch. | Finish ingestion success/failure evidence, live/client discovery checks, reference-hardware timing and requirement/PR/test/note traceability. Fix discovery integration issues. |
| **3 — Srijan** | Finish saved-interest counts, channel/category rankings, medians/bins and unknown counts; period comparison/validation with supported timestamps. Implement `recommend_videos` and `analyse_engagement` adapters with account/access/quota handling. | Finish topic-selection policy, two-account/partial-source and analytical tests, `brain-refine`, `brain-query`, research notes and FR-3/FR-4 evidence. |
| **4 — Aditya** | Connect discovery to proposals; implement/test `propose_playlist`. Work with Kkshiteej on trusted confirmation and `create_playlist`; start `video-to-playlist`. | Evaluate the full skill, cancellation, revision/stale approval, replay, partial failure and recovery. Complete FR-5/client evidence and demo preparation. |

Aditya can work immediately: existing playlist logic is already merged. Use the merged
video discovery tools now; no channel-discovery dependency blocks playlist integration.
Enabling writes still requires a verified human-confirmation flow for the exact proposal.

## Infrastructure status carried forward from Session 15

Already merged and offline-tested:

- Disconnect purges tokens, cache, proposals, versions and creation progress, verifies
  deletion, and blocks reuse after failed deletion until a retry succeeds.
- CI includes secret scanning, skill/brain/ADR checks and stdio checks. `local-check`,
  its skill, ADR-001 and Kkshiteej's research/evaluation evidence are implemented.
- Discovery uses shared unit/search ledgers with conservative method-level charging.

Still outstanding: real OAuth/client verification, trusted confirmation, Aditya's
creation/recovery preflight review, and cross-process reservation safety. Open reservations
are process-local; follow the existing guidance to run one server per data directory.
See [Person 1 evidence](evidence/kkshiteej-acceptance.md). Do not redo completed deletion
work merely because an older handoff assigned it.

## Integration checkpoints

1. **First hour:** confirm tool signatures, account/error shapes and the chosen MCP client.
   Start the channel PR review and the confirmation feasibility check; do not wait for
   round-robin handoffs. Only owners/coordinated edits should change shared files.
2. **Day 1 midpoint:** share small tested increments and blockers. Check channel/discovery
   connections, analytics timestamp semantics and confirmation feasibility.
3. **End of Day 1:** review/integrate working increments and run the combined suite. List
   every missing tool, skill and acceptance check with an owner. No critical increment
   should exist only in someone's unshared local checkout.
4. **Day 2 first half:** finish remaining behaviour and evaluations, merging reviewed PRs
   in small batches. Update dependent branches and recheck affected workflows.
5. **Final 4–6 hours:** freeze feature additions/shared contracts; focus on integration
   fixes, full checks, demo rehearsal and submission evidence. If the available window is
   shorter, reserve its final third for this step.

Push meaningful tested increments to personal branches; merge through reviewed PRs after
CI passes. Do not save four large merges for the last hours or make artificial daily commits.

## Priority and fallback decisions

Fix startup/integration, missing adapters, failed checks, access/deletion/quota problems
and confirmation blockers first. Complete required features, skills and evidence next.
Defer optional ranking experiments, extra URL formats, cosmetic expansion and broad refactoring.
The schedule is a target, not a guarantee; report unfinished requirements honestly.

If trusted confirmation cannot be verified, keep writes disabled. Demonstrate proposals
and offline recovery, marking live creation/FR-5 acceptance incomplete. This is a fallback
presentation, not completion of confirmed creation. Likewise, insufficient-history handling
must not replace temporal-comparison tests on fixtures with valid history. Live checks without
credentials are blocked/skipped, not passed. No requirement is waived because time is short.

## Preserved playlist decisions

- Use account-scoped `youtube://proposals` and `youtube://proposals/{proposal_id}` resources.
- Creation confirmation must display exact account, title, privacy, ordered items and
  constraints and return an explicit human action; model text/arguments are not approval.
- Exactly one marker match in a complete available playlist listing can settle uncertain
  creation as applied. Zero matches remain uncertain. Multiple matches, truncation,
  unavailable listings or missing descriptions require manual inspection.
- Insertion recovery requires exact ordered readback. Absence alone is not proof of failure.
  Never automatically retry uncertain writes; resume requires fresh approval.

## Final submission checklist — still pending final verification

- [ ] Account for all seven tools and their actual verified/blocked status. This branch
  implements three discovery tools; the other four remain with Srijan and Aditya.
- [ ] All five skills have instructions and success/failure evaluation records. Only
  `local-check` is currently present; the other four remain outstanding.
- [ ] Each member supplies sourced notes, note-linked decisions and requirement/PR/test/
  skill/evaluation links. Run strict validation once all skills exist.
- [ ] Integrated main passes build, lint, formatting, tests, examples and required CI checks.
- [ ] Demonstrate complete workflows in the selected client, including errors, limits,
  account isolation, deletion, confirmation/cancellation and recovery where verified.
- [ ] Separate fixture, scripted-provider and live evidence. Record every unresolved gap.
- [ ] Rehearse setup from a clean checkout and the final demo; record the submission commit,
  reproducible commands, results, limitations and artifacts.

## Verification and delivery status

Final Session 16 verification is recorded in [Person 2 evidence](evidence/ridwan-discovery.md).
The inherited main baseline passed 869 tests. Session 16 passed 968 tests, lint, formatting,
offline build, all eight examples and documentation checks. Repository validators passed
with four missing-skill warnings; strict skill completeness is still outstanding. No live Google call
or real desktop-client confirmation was performed. Merge into main remains a manual,
reviewed PR step for Ridwan and the team.
