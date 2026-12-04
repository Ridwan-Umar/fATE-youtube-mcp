# YouTube Video Intelligence MCP Server — Project Report

**Course:** Software Engineering Lab (CSE 303), IIIT Bangalore
**Team name:** fATE
**Members:** Kkshiteej N. Tiwari (BT2024154) · Ridwan Umar (BT2024217) · Aditya Mittal (BT2024188) · Srijan Gupta (BT2024098)
**Repository:** https://github.com/Ridwan-Umar/fATE-youtube-mcp (submission tag `v1.0.0`)


## 1. Cover and summary

**Problem.** AI assistants cannot use YouTube data safely on their own. We built a Model
Context Protocol (MCP) server that gives an MCP client (for example Claude Desktop) a small set
of typed tools over the official YouTube Data API v3. The tools summarise videos, find similar
videos and channels, recommend videos from a user's saved interests, analyse those interests,
and propose playlists that are created only after a human approves the exact proposal.

**Result.** Python 3.12 package, 1,055 automated tests (1,050 offline, 5 live), CI, five
project skills, a 31-note Second Brain, five ADRs and live evidence for discovery and personal
reads. See `README.md` and `docs/srs-traceability.md`.

## 2. Scope and FR status

| Requirement | Status | Evidence |
|---|---|---|
| FR-1 Video summary and similar videos | **Done** (live) | `docs/evidence/live-public-2026-12-02.md` |
| FR-2 Similar channels | **Done** (live) | same; `docs/channel-discovery.md` |
| FR-3 Personal recommendations | **Done** (live, read-only OAuth) | `docs/evidence/live-oauth-2026-12-04.md` |
| FR-4 Saved-interest analysis | **Done** (live; period comparison tested offline) | same; `docs/personalisation.md` |
| FR-5 Constrained playlists with confirmed creation | **Partial** — constraints, proposals, confirmation flow and recovery are done and tested offline; no live write yet | `docs/video-to-playlist-evaluation.md` |

Out of scope by design: transcripts, watch history, scraping and downloads.

## 3. Architecture and key design decisions

**Layers** (`docs/architecture.md`, with class, ER and sequence diagrams):
MCP server and resources → feature modules (`discovery/`, `personalisation/`, `playlists/`)
→ provider interface (`providers/base.py`) → fake, real or cached provider → Google.
Infrastructure (`infrastructure/`: OAuth, cache, quota, retries) sits beside the provider.

| Decision | Why | Record |
|---|---|---|
| One provider boundary; only `providers/youtube.py` talks to Google | Every feature can be built and tested offline against one shared fake; one place for error mapping | ADR-001 |
| Whole-workflow quota reservation before the first call | A refused workflow makes zero requests; YouTube quota is per project, not per user. Since 4 Dec reservations live in SQLite with a lease, so several processes cannot overspend | `docs/provider-writes-and-quota.md` |
| Account-bound, versioned playlist proposals; write only after MCP elicitation of the exact version | Human confirmation cannot be skipped by stale versions or by text in video metadata | ADR-004 |
| Writes are never retried; uncertain writes are reconciled by reading back a marker | Retrying a write could create duplicate playlists | ADR-004, `playlists/creation.py` |
| Deterministic TF-IDF/cosine similarity with reasons | Explainable, cheap, testable; no model calls needed | ADR-005, ADR-006 |
| Single in-memory snapshot of a user's sources per tool call | Consistent counts and account isolation | ADR-003 |
| `None` means "not supplied"; defined error categories with recovery text | No invented data; clients get actionable errors | `errors.py`, SRS 3.4 |
| Read-only OAuth scope by default; tokens outside Git; verified deletion on logout | Least privilege and privacy | `docs/auth-and-privacy.md` |

## 4. Testing and quality of AI-generated code

- **Levels:** unit (models, config, similarity, constraints, quota), integration
  (`tests/providers/` against a scripted Google client, 313 tests; `tests/infrastructure/`,
  135), system (MCP-driven tool tests in each feature folder and `tests/test_server.py` over
  stdio), negative/security (invalid input makes zero calls, TQ-4 API errors, scopes, token
  secrecy, prompt injection, disconnect deletion, secret scanning).
- **Fixtures and fakes:** `tests/fixtures/`, `providers/fake.py`. Live tests in `tests/live/`
  run on a schedule (`.github/workflows/live.yml`) with a fixed 40-unit budget.
- **CI:** build, Ruff lint and format, tests, all examples, secret scan, skill/brain/ADR
  validation and a stdio server start (`.github/workflows/ci.yml`). `scripts/local_check.py`
  runs the same checks locally with PASS/FAIL/SKIPPED per step.
- **Defects:** `docs/defect-log.md` lists 9 defects, each with its fix and regression test.
  Four were found only by live runs (D-01, D-02, D-07, D-08) — fixture success was not enough.
- **AI-generated code quality:** most code was written with AI assistants and kept only after
  tests, lint and review against the contracts. Weak spots we found: AI-written tests that
  passed for the wrong reason (D-04: a patched test silently re-ran the whole suite), error
  mapping that looked complete offline but missed real Google responses (D-07, D-08), and
  documents that claimed work was "uncommitted" or "not run" after it was done. We treat
  AI output as unreviewed until a test or a person checks it.

## 5. Agent skills and Second Brain usage

| Skill | What it does | How we used it |
|---|---|---|
| `local-check` | Build, lint, test, start the server, call a tool, report each step | Before every PR and for the live runs (`--live-video-id`, `--live-account`) |
| `video-to-playlist` | Metadata-based proposal; creation only through verified human approval | Evaluated in 15 offline scenarios, including declined approval and prompt injection |
| `brain-ingest` | Turn a source or AI session into attributed, requirement-linked notes | Ten primary-source notes with a provenance ledger (`docs/evidence/ridwan-ingestion.md`) |
| `brain-refine` | Organise notes (PARA), merge duplicates, fix backlinks | Kept the vault consistent as four people added notes |
| `brain-query` | Answer questions or draft SRS/ADR text from the brain, with citations | Drafting ADR and design text with sources |

**Second Brain** (`brain/`): 22 research notes on YouTube API behaviour (quota, page tokens,
error reasons, OAuth revocation, playlist reconciliation), 9 session/project notes and a
dated log. Every ADR and skill must cite a note, and CI checks note fields and links. The
brain was where we recorded *why* a rule exists (for example, why writes are never retried),
so later sessions and other members did not have to rediscover it.

## 6. AI-assisted development

- **Where it helped:** scaffolding contracts and tests quickly; writing the provider's
  pagination and error mapping; turning ADR decisions into code; keeping docs, changelog and
  the SRS matrix in step with the code.
- **Where it went wrong:** confident status text that was out of date; tests that hung or
  passed vacuously (D-04); missed real-world API responses (D-07 disabled API reported as an
  item refusal; D-08 revoked access crashed the personal tools). One AI session also had to be
  stopped from marking unverified acceptance items as done.
- **Instances of human need:** creating the Google Cloud project, OAuth consent screen and
  enabling the API; approving consent in a browser; obtaining TA approval for the 16 GB
  reference machine; deciding that playlist writes stay disabled until a real client's
  confirmation dialog is checked; and human review of AI-authored evidence, which an AI
  sign-off cannot replace.

## 7. Team process

| Member | Role | Commits (non-merge) | Main contributions |
|---|---|---|---|
| Kkshiteej N. Tiwari | Person 1 — server, provider, OAuth, quota, cache, CI | 60 | Shared contracts, fake and real providers, OAuth and verified disconnect, quota and cache, CI and `local-check`, live runs, SRS matrix |
| Ridwan Umar | Person 2 — discovery and research ingestion; repository owner | 14 | Scorer, FR-1 and FR-2 tools, ADR-005/006, `brain-ingest`, performance evidence |
| Aditya Mittal | Person 4 — playlists | 18 | Constraints, selection, proposals, confirmed creation and recovery, ADR-004, `video-to-playlist` |
| Srijan Gupta | Person 3 — personalisation | 11 | Profiles, collection, FR-3/FR-4 tools, ADR-003, `brain-refine`/`brain-query`, quota lease fix |

Counts are from `git shortlog --no-merges` on `main` (22 merged pull requests). Commit counts
reflect working style, not effort; AI-assisted sessions produced larger commits.

- **Communication:** a team WhatsApp group for day-to-day coordination. Work was handed over
  through dated handoff files in `docs/` and the brain log; changes reached `main` through
  pull requests.
- **Ownership:** `AGENTS.md` assigns each area an owner; changes to shared contracts were
  proposed to their owner first.
- **Disagreements:** resolved through discussion in the WhatsApp group; for example, the
  team agreed to keep playlist writes disabled until a client's confirmation UI is verified.

## 8. Challenges

- **Technical:** YouTube's per-project quota (10,000 units, 100 searches) forced
  whole-workflow budgeting; uncertain writes needed marker-based reconciliation; OAuth
  revocation applies to the whole grant, which exposed D-08; MCP client support for
  confirmation dialogs is uneven.
- **Team and coordination:** four people editing shared contracts and docs; conflicting edits
  to the changelog and SRS matrix; keeping one current handoff instead of many.
- **AI-related:** stale or over-confident status text, duplicated IDs in shared logs (two
  defects were both numbered D-08), and the need to re-verify every AI claim with a command.

## 9. Learnings and individual reflections

- **Team learnings:** a strict provider boundary made parallel work possible; live runs find
  bugs that fixtures do not; writing *why* in ADRs and the brain saved time later; honest
  "offline / live / open" status is more useful than a green checklist.

## 10. Limitations and future work

- No live playlist write yet; it waits for a verified client confirmation dialog.
- A live OAuth consent denial was not recorded (covered by offline tests).
- Human evaluator sign-off on the evidence records and stage review notes are still open.
- Metadata-only similarity; future work could add embeddings, caption-based summaries where
  permitted, and a hosted multi-user deployment with server-side token storage.
