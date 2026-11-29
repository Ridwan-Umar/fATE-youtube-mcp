# Session 14 handoff — final two-day team plan

Ridwan, Person 2 → Kkshiteej, Person 1 · 29 November 2026 · AI-assisted; human review pending.
Branch: `ridwan/video-discovery-tools`, based on main `4000770` (Aditya's Session 13 merged).
This is the single current handoff. It carries forward unfinished Session 13 tasks; the
previous handoff remains available in Git history.

**Deadline update: only two working days remain. All four members should work in
parallel now; do not wait for a personal handoff.** Kkshiteej remains the recipient of
the shared-infrastructure tasks below, not the only person who should continue. This
plan does not assign a project leader or change the original module ownership.

Day 1 and Day 2 mean the team's remaining work windows, not an assumed calendar deadline.
The schedule is a target, not a guarantee that every remaining requirement fits. Keep
unfinished requirements visible and report blockers early instead of claiming completion.

## Start here — first hour

1. Ridwan prepares the current discovery branch for the team's manual PR process.
   Kkshiteej reviews the provider pagination, shared-ledger use and server registration;
   another available teammate can review discovery behaviour. Merge only after review
   and passing checks. Session 14 is delivered on `ridwan/video-discovery-tools`; it becomes
   part of main only after the team merges its PR.
2. Each person starts their assigned remaining module on a separate branch from current
   main. Independent work can begin immediately; work using the new discovery tools
   should incorporate the reviewed Session 14 changes once merged.
3. Agree on the remaining tool signatures, result/error shapes, runtime registration and
   chosen MCP client. Kkshiteej coordinates shared-file edits; feature owners supply their
   adapters and tests. Avoid simultaneous independent edits to `server.py` or shared models.
4. Aditya and Kkshiteej check whether the chosen client can provide trusted confirmation.
   Resolve this feasibility question on Day 1; do not discover it during the final demo.

## Person-by-person delivery plan

Each row is work within the person's original portion. Existing completed modules should
be reused. Tests, skills and evidence are deliverables, not optional polish.

| Person | Day 1: implement and integrate | Day 2: finish and verify |
|---|---|---|
| **1 — Kkshiteej** | Review/integrate Session 14; wire proposal/progress deletion into disconnect with success/failure tests; review quota/page bounds; coordinate registration of teammates' tools; investigate real-client confirmation with Aditya. Start `local-check` and missing CI validators. | Finish `local-check` including failure/skipped-step reporting; run build/lint/tests, secret scanning and skill/brain validation; verify setup, OAuth/account isolation and deletion; coordinate the integrated startup and read-only client check. |
| **2 — Ridwan** | Deliver the current discovery PR first. Implement supported channel-reference parsing, channel resolution, documented upload sampling and deterministic channel similarity, with fixtures and missing-data/tie tests. Add `find_similar_channels` and its MCP tests. | Finish/evaluate `brain-ingest`, the note template and outstanding sourced research notes; verify video/channel discovery through MCP; record performance and FR-1/FR-2 acceptance evidence and fix discovery integration failures. |
| **3 — Srijan** | Complete saved-interest counts, channel/category rankings, known-duration median/bins and unknown counts. Implement period validation/comparison using supported timestamps, plus explicit insufficient-history handling. Wire `recommend_videos` and `analyse_engagement` with account/access/quota checks. | Finish recommendation topic-selection policy and outstanding MCP tests; verify two-account isolation, empty/partial sources and analytical fixtures. Implement/evaluate `brain-refine` and `brain-query`, complete notes and FR-3/FR-4 evidence. |
| **4 — Aditya** | Connect candidate discovery to playlist proposals; add `propose_playlist` MCP tests. Implement/test the confirmation adapter with Kkshiteej's client support; register `create_playlist` only when the trusted-confirmation requirement is met. Start `video-to-playlist`. | Evaluate `video-to-playlist` across summary → discovery → proposal → confirmation → outcome. Verify cancellation, stale/revised proposals, replay, partial failure and recovery. Record FR-5 evidence; assist with the integrated demo. |

**Important for Aditya:** substantial playlist logic is already implemented. Continue its
MCP/client integration and product skill now; there is no need to wait for another
round-robin handoff. Aditya owns playlist confirmation policy/adapter; Kkshiteej supports
the host/runtime integration. Any real write still requires explicit approval of that
specific proposal.

## Checkpoints and integration cutoff

| Checkpoint | Required outcome |
|---|---|
| Day 1 midpoint | Each member shares one small tested increment and any blocker. Confirm the client-confirmation approach, channel/provider interfaces and analytics timestamp semantics. Redirect help to blockers without silently changing ownership. |
| End of Day 1 | Review and integrate working feature increments, then run the combined suite. List every missing tool, skill or acceptance check with an owner. No feature should exist only as an unshared local implementation. |
| Day 2 first half | Finish remaining planned behaviour and skill evaluations, then review/merge in small batches. Use authorized live/client checks where prerequisites are available; record skipped or blocked checks explicitly. |
| Final 4–6 hours of Day 2 | Freeze feature additions and shared contracts. Focus on integration fixes, full checks, demo rehearsal, documentation and submission evidence. If the work window is shorter, reserve its final third for this step. |

Push coherent tested increments to personal branches and use reviewed PRs into main.
After shared changes merge, update dependent branches and run their affected checks.
Do not wait until the last hours to combine four large branches. Daily commits should
record actual work; avoid empty or artificial commits just to increase counts.

## Priority when time becomes tight

1. **Resolve blockers first:** broken startup/integration, failing checks, missing feature
   adapters, incorrect access/deletion/quota behaviour and unverified write confirmation.
2. **Complete required behaviour and evidence:** all five features, seven tools, five
   skills, analytical/discovery fixtures, failure paths and requirement-to-test links.
   These remain SRS requirements even if time runs out.
3. **Defer optional polish:** ranking experiments, extra URL variants, convenience features,
   broad refactoring and cosmetic documentation expansion. Stabilize existing interfaces.

If client confirmation cannot be verified, keep creation disabled, demonstrate the proposal
and offline recovery tests, and mark live creation/FR-5 acceptance incomplete. This is a
fallback demonstration, not completion of the confirmed-creation requirement. Likewise,
insufficient-history handling must be tested; it must not replace temporal comparison
tests with fixtures that actually contain valid history. Missing credentials or live
evidence should be reported as blocked/skipped, never as passed.

## Final submission checklist — shared responsibility

- [ ] All seven tools are accounted for: `get_video_summary`, `find_similar_videos`,
  `find_similar_channels`, `recommend_videos`, `analyse_engagement`, `propose_playlist`,
  `create_playlist`. Record verified behaviour and any remaining block for each.
- [ ] All five skills have usable instructions and success/failure evaluation records:
  `brain-ingest`, `brain-refine`, `brain-query`, `local-check`, `video-to-playlist`.
- [ ] Each owner completes their sourced notes, note-linked design decisions and links
  between requirements, implementation, tests, PRs and evaluation evidence.
- [ ] Latest integrated main passes build, lint, formatting, offline tests and examples;
  required CI secret/skill/brain checks are present and pass.
- [ ] Demonstrate supported workflows through the selected MCP client, including explicit
  limits, errors and missing data. Separate synthetic evidence from live evidence.
- [ ] Playlist writes have verified human confirmation, cancellation and recovery;
  disconnect deletion and account isolation are checked. Record unresolved gaps honestly.
- [ ] A teammate follows setup from a clean checkout; rehearse the demo and record the
  final commit, commands/results, limitations and submission artifacts.

Checkboxes above are pending final checks, not a claim that the current branch satisfies
them. Every member supplies evidence for their own portion; Kkshiteej coordinates the
shared runtime/CI checks as part of Person 1's existing responsibility.

## What Ridwan added

- Local parsing of supported video IDs/watch/share/shorts/live/embed URLs.
- Extractive, explicitly metadata-based summaries with missing fields and coverage.
- Seed metadata → bounded candidates → real TF-IDF → explained similar-video results.
- `get_video_summary` and `find_similar_videos` MCP tools, registered by the standard
  entry point when a provider is configured. Read-only; no account selection or writes.
- Complete unit/search preflight reservations and conservative page-bound charging.
- Tests through MCP, real-provider scripted integration and an offline example.
- [Workflow documentation](video-discovery.md), [ADR-005](adr/005-video-discovery.md)
  and a sourced [research note](../brain/resources/video-metadata-retrieval.md).

No shared model, error, configuration or provider signature changed. Review the narrow
shared-file edits: `server.py` registration, `providers/youtube.py` pagination/request
parameters and the new fixture example in CI. Sparse paged reads now stop at
`ceil(max_results/50)` calls, report truncation and stop on repeated tokens. This also
affects personal listings/uploads using the same loop. Video ID lookups omit `maxResults`.

## Next work for Kkshiteej

1. **Carry forward Aditya's deletion task:** add `runtime.proposals.delete_account` to
   `Runtime.disconnect` purgers. Include proposals and creation progress in deletion
   verification/reporting. Test success and failure; failed deletion must block reuse.
2. Review public discovery registration, page bounds and use of both runtime quota ledgers.
   Charging is conservative at provider-method boundaries: cached/short/error responses can
   cost fewer remote requests. Exact request receipts and cross-process reservation safety
   remain infrastructure follow-ups; do not describe this as exact API usage accounting.
3. **Carry forward trusted confirmation:** keep playlist creation disabled until a real
   client shows the exact account, title, privacy, ordered items and constraints and returns
   an explicit human action. A model argument or synthetic test is not confirmation.
4. Review Aditya's creation/recovery preflight reads against provider pagination and costs.
   Preserve the Session 13 reconciliation decisions below, and re-run checks after changes.

## Kkshiteej status — Session 15 (29 November 2026, AI-assisted; human review pending)

Work is in the local working tree, not yet committed or reviewed.

1. **Done:** `Runtime.disconnect` purges `cache` and `proposals` (proposals, versions,
   creation progress), each named in the report. An unverified deletion records
   `deletion_incomplete`. This blocks credentials and login until a retried logout verifies
   deletion. Success, isolation, failure, exception and retry are tested
   (`tests/infrastructure/test_disconnect.py`).
2. **Reviewed, unchanged:** discovery registration uses both runtime ledgers; page bounds
   charge conservatively. The remaining follow-up is cross-process reservation safety:
   open reservations live in one process. Run one server per data directory.
3. **Still blocked:** trusted confirmation. No real MCP client has been connected, so
   `create_playlist` stays unregistered. Aditya and Kkshiteej still need to pick a client
   and test its elicitation UI.
4. **Not done:** reviewing Aditya's creation/recovery preflight reads against provider
   pagination and costs. It needs Aditya's walkthrough.
5. **Done:** CI secret scan, skill, brain-note and ADR validators
   (`scripts/check_repository.py`), plus stdio server checks. `local-check` script and
   skill, ADR-001, three research notes and the
   [Person 1 evidence record](evidence/kkshiteej-acceptance.md).

For teammates: `brain-ingest`, `brain-refine`, `brain-query` and `video-to-playlist` still
need a `SKILL.md`. Each one needs `name` equal to its directory, a `description` and at least
one `[[brain-note]]` citation. CI reports them as warnings now. Run
`python scripts/check_repository.py --strict` before submission to make them errors. Every
note under `brain/<folder>/` needs `title`, `author`, `date`, `type`, `source` and
`related_requirements`.

## Preserved playlist decisions and limits

- Account-scoped `youtube://proposals` and `youtube://proposals/{proposal_id}` are accepted.
- `ProposalStore.delete_account` already deletes proposals, versions and creation progress
  transactionally; runtime wiring is still outstanding.
- Exactly one marker line match in a complete, available playlist listing can settle
  uncertain creation as applied. Zero matches remain uncertain. Multiple matches,
  truncation, unavailable listings or missing descriptions require manual inspection.
- Insertion reconciliation requires exact expected item order. Absence alone is not proof
  of failure. Never retry uncertain writes automatically; resume needs fresh approval.

## Current progress snapshot

Ridwan's current package is estimated at approximately 65–70%, subject to review, rather
than a formal acceptance score. His new video tools remain on this feature branch until its PR
is merged. The two-day plan above prioritizes remaining deliverables and integration over
percentage targets. The deadline does not make incomplete or unverified work complete.

## Existing Session 14 verification — not final submission results

Checked locally on 29 November 2026 in the locked Python 3.12 environment:

| Check | Result |
|---|---|
| Full pytest suite | 824 passed; 98 more than base main |
| Ruff lint | Passed |
| Ruff formatting | 118 files already formatted |
| Offline package build | Source distribution and wheel built |
| All seven examples | Passed, including new MCP summary/discovery calls |
| Documentation links | Local Markdown/wiki links checked; one current handoff |
| Git whitespace check | Passed |

All automated runs use synthetic fixtures or scripted services; no credentials or live
YouTube calls were used. See [video discovery](video-discovery.md) for focused commands.
These results are offline integration evidence, not final live acceptance.

Delivery uses the feature branch `ridwan/video-discovery-tools`. Ridwan should open a PR
with base `main`, obtain teammate review, wait for CI, then merge manually. Pushing the
feature branch does not update main. No live Google or real desktop-client confirmation
check has been performed.
