# Brain activity log

## 2026-12-04

- Ridwan reported TA approval to use the measured 16 GB machine instead of the
  original 8 GB reference. Recorded the [exception](../docs/evidence/reference-hardware-approval.md)
  and accepted the existing passing benchmark under it. Timing values remain
  unchanged; human/client acceptance remains separate. This supersedes the
  hardware gap described in the earlier entry below.

- Codex for Ridwan reviewed the merged discovery fixes and completed the Person 2
  submission package. The discovery suite passed 301 tests; both fixture demos
  passed and the measured 16 GB benchmark met the numerical timing thresholds.
  Corrected stale contracts and the single handoff. Exact 8 GB acceptance and
  human/client sign-off remain open. See [[person-2-final-review]]. This is a
  dated AI-session record, not an additional research-ingestion output.

## 2026-11-27

- Aditya and Codex implemented and tested playlist constraints and read-only fixture selection from the Session 7 handoff. The shared AT-05 preview selected eligible 20-minute items within the 40-minute bound. See [[playlist-selection-session]].

## 2026-11-28

- Aditya and Codex reviewed Kkshiteej's merged provider write and quota contract, added the SQLite proposal lifecycle with version-specific write markers, and tested persistence, account isolation, stale versions, cancellation and concurrent edits. Researched MCP human confirmation and YouTube playlist readback. Related notes: [[playlist-proposal-lifecycle-session]], [[mcp-human-confirmation]], [[playlist-write-reconciliation]]. Human code review remains pending.

## 2026-11-29

- Ridwan and Codex added channel-reference parsing, bounded description/upload similarity,
  request-local deadline checks and `find_similar_channels` through the existing provider,
  scorer and ledgers. Tests include fake/scripted providers and MCP calls. Human review and
  live verification remain pending. See [[channel-discovery-session]],
  [[channel-references-and-sampling]] and [[metadata-ranking-interpretation]].

- Ridwan and Codex added video-reference parsing, extractive metadata summaries, seed-based
  similar-video discovery and two read-only MCP adapters. Added quota preflight and bounded
  provider pagination, with offline tests and an MCP example. Human review and live checks
  remain pending. See [[video-discovery-session]] and [[video-metadata-retrieval]].

- Aditya and Codex added the offline playlist create, replay and recovery service on then-current main interfaces. Confirmed the proposal-resource decision, documented exact-marker reconciliation and kept the gate disabled because the real client UI was unverified. At that handoff checkpoint, Kkshiteej was assigned proposal deletion; Session 15 completed and merged that work. Related note: [[playlist-creation-orchestration-session]].
- Aditya and Codex synced the Session 16 main baseline, added playlist proposal/status/reconciliation MCP tools, resolver-based approval for both supported protocol flows, the `video-to-playlist` skill/evaluation and write-scope preflight. Kkshiteej's disconnect purge was already merged and not duplicated. No real client or YouTube write was used; channel eligibility preflight and human confirmation remain open. See [[playlist-creation-orchestration-session]] and the [current handoff](../docs/workflow-session-14-handoff-kkshiteej.md).

- Kkshiteej and an AI assistant wired proposal and creation-progress deletion into runtime
  disconnect. Failed deletion now blocks reuse. They also added CI secret, skill, brain-note
  and ADR validators, the `local-check` script and skill, ADR-001 and three sourced research
  notes. The full local-check passed offline; the live step was skipped. Live OAuth,
  real-client confirmation and cross-process quota remain open. See
  [[infrastructure-final-session]].

## 2026-11-30

- `ING-2026-11-30` — Codex for Ridwan applied `brain-ingest` at `957871a` to
  ten official references and the questions in the
  [input/output ledger](../docs/evidence/brain-ingest-inputs.json).
  Result: ten new research notes in `resources/`, indexed above; existing
  contributors' notes and attribution preserved. Related requirements are in
  each output. Source findings and project interpretations are separated.
  Public documentation was read; no authenticated YouTube operation occurred.
  Evaluator: Codex (self-evaluation); human source/PR review remains pending.

- `ING-EVAL-2026-11-30` — self-evaluation by Codex for Ridwan. Duplicate/replay,
  missing provenance, unavailable web input, synthetic conflicting source text
  and a broken-link failure were exercised. E02-E07 inputs and actual outputs
  are in the [evaluation record](../docs/evidence/brain-ingest-evaluation.json).
  Duplicate, failed and synthetic intake added zero verified research notes.
  Synthetic mutations were confined to an isolated vault. See the
  [acceptance evidence](../docs/evidence/ridwan-ingestion.md) for expectations,
  results and limits; human evaluation remains pending.

- Srijan's Session 18 added recommendation and analytics MCP adapters, evaluated both project knowledge skills, and indexed three sourced notes. The shared fake, scripted Google service and SDK client supply offline evidence. See [[personalisation-session]].

## 2026-12-02

- Kkshiteej, with an AI coding assistant, made the project's first live YouTube requests:
  public reads with an API key, no OAuth. They also added the channel-eligibility preflight
  and the scheduled live-test workflow. The live run found and fixed two discovery defects
  that the fixtures missed. See [[live-integration-session]].

## 2026-12-04

- Kkshiteej, with an AI coding assistant, closed the cross-process quota gap: reservations
  now live in the shared SQLite file with a renewable lease, so several server processes
  cannot overspend one budget. Live OAuth, personal live reads and real-client playlist
  confirmation still need the owner's credentials and a chosen client. See
  [[youtube-quota-and-cache-policy]].

- Codex checked the merged personal-tool evidence on Srijan and ran the full suite.
  A two-connection regression exposed a stale quota lease that could spend another
  workflow's unit. The fix rejects the charge before the provider call. The stage
  retrospective and FR-4 walkthrough record the evidence available for human review.
  See [defect D-08](../docs/defect-log.md) and [personal tool evidence](../docs/evidence/srijan-personalisation.md).
