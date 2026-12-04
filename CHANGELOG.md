# Changelog

All notable changes to the YouTube Video Intelligence MCP server (SRS 2.6, 6.2).
Dates are when the work landed. There are no release tags yet; the Stage 4 release will be
the first (`v1.0.0`). The format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Cross-process quota reservations (4 Dec, Kkshiteej): with a `QuotaStore`, open reservations
  are stored in the shared SQLite file and checked in one write transaction, so several
  server processes on one data directory can no longer overspend together. Holds have a
  15-minute lease renewed by each charge, so a crashed process cannot hold units forever.
- `local_check.py --live-account <name>`: live personal-tools check that reports counts only.
- Live OAuth evidence: read-only consent and both personal tools over stdio (4 Dec).
- Channel-eligibility preflight: `get_own_channel` (`channels.list mine=true`) runs before
  any playlist write. An account without a channel gets `channel_required` and nothing is
  written (FR-5.7, TQ-4).
- Scheduled live-test workflow `.github/workflows/live.yml` and `tests/live/`, capped at 40
  units and 3 searches per run (TQ-5).
- Prompt-injection test: metadata claiming approval cannot bypass confirmation (NFR-SA1).
- `logout` states that local deletion does not delete YouTube data (NFR-S3).
- The benchmark also measures NFR-P1 validation and quota-check time.
- SRS traceability matrix, defect log and live public-read evidence.

### Fixed
- A grant revoked while a stored access token still looked valid crashed the personal tools;
  it now gives `expired_access` and marks the account revoked (D-08, found live on 4 Dec).
- A paused workflow now receives a quota error if another workflow has reclaimed
  its expired reservation. The refused attempt leaves both workflows' budgets intact.
- A disabled YouTube Data API (`403 accessNotConfigured`) was reported as an item refusal;
  it now names the Cloud project setting to enable (D-07, found live on 4 Dec).
- Channel discovery's search query was too narrow live (1 candidate instead of 4); it now
  uses six distinct topical terms (D-01).
- Match reasons listed timestamps and function words; they now list the terms that
  contribute most to the score (D-02).

### Changed
- CI runs all nine examples.

## 2026-11-30
- Srijan: `recommend_videos` and `analyse_engagement` MCP tools; `brain-refine` and
  `brain-query` evaluations (PR #11).
- Ridwan: `brain-ingest` skill, research-note template and ten sourced notes (PR #12).

## 2026-11-29
- Kkshiteej: real YouTube provider, OAuth and token storage, account-scoped cache, persistent
  quota, MCP resources, `youtube-mcp-auth`, verified disconnect deletion, CI validators,
  `local-check` (PR #8).
- Ridwan: video summary, similar-video and similar-channel MCP tools (PRs #7, #9).
- Aditya: playlist creation orchestration, recovery, gated MCP write tools and the
  `video-to-playlist` skill (PRs #6, #10).

## 2026-11-28
- Aditya: persistent, versioned, account-bound playlist proposals (PR #5).

## 2026-11-27
- Kkshiteej: whole-workflow quota reservations, write-outcome contract and fake writes.
- Aditya: playlist constraints, eligibility filtering and preview selection (PR #4).

## 2026-11-26
- Kkshiteej: configurable fake provider and the first CI workflow.
- Srijan: bounded personal-source collection and explicit-topic recommendations (PR #3).
- Ridwan: bounded video-candidate retrieval (PR #2).

## 2026-11-25
- Ridwan: TF-IDF metadata scorer and scoring contract.
- Srijan: source-aware interest profiles and two-account fixtures.

## 2026-11-24
- Kkshiteej: project setup, shared models, limits, errors, provider interface and server
  skeleton.
