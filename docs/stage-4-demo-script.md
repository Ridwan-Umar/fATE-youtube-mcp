# Stage 4 demo script and talking points

- **Prepared:** 4 December 2026 by Kkshiteej, for the whole team. Each presenter should
  check their own section against their evidence before presenting.
- **Rule for the demo:** show only what the evidence supports. Say "offline" or "not yet
  verified" wherever a row in the [SRS matrix](srs-traceability.md) says so.

## 1. Opening (1 minute)

- An MCP server that lets an AI client work with YouTube through the official Data API v3:
  summaries, similar videos and channels, personal recommendations, saved-interest analysis
  and confirmed playlist creation.
- Built on one provider boundary ([ADR-001](adr/001-provider-boundary.md)): only the
  provider talks to Google, so every feature is tested offline against a shared fake.

## 2. Live demo order (8–10 minutes)

| # | Presenter | Show | Command or input | Evidence |
|---|---|---|---|---|
| 1 | Kkshiteej's notes / any | One-command health check | `uv run --locked python scripts/local_check.py` | [local-check](../skills/local-check/SKILL.md) |
| 2 | Ridwan | Video summary | `get_video_summary` with `rfscVS0vtbw` | [live public](evidence/live-public-2026-12-02.md) |
| 3 | Ridwan | Similar videos and channels | `find_similar_videos`; `find_similar_channels` with `@freecodecamp` | [Person 2 package](person-2-submission.md) |
| 4 | Srijan | Saved-interest analysis | `analyse_engagement` (no input) | [live OAuth](evidence/live-oauth-2026-12-04.md) |
| 5 | Srijan | Recommendations | `recommend_videos` (no topic) | same |
| 6 | Aditya | Playlist proposal | `propose_playlist`, for example 40 minutes of Python in English | [playlist evaluation](video-to-playlist-evaluation.md) |
| 7 | Aditya | Confirmation gate | Show that creation is disabled until the client's approval UI is verified | [ADR-004](adr/004-playlist-confirmation.md) |
| 8 | Any | Quota | Read `youtube://quota/status` before and after a call | [quota](provider-writes-and-quota.md) |

Use the MCP Inspector or the selected client. Set `YOUTUBE_API_KEY`,
`YOUTUBE_MCP_CLIENT_SECRETS` and `YOUTUBE_MCP_ACCOUNT=main`, then run
`uv run youtube-mcp-auth login main` once before the demo. Keep
`YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=false` unless the confirmation UI has been checked.

## 3. Engineering talking points (3 minutes)

- **Quota safety:** every workflow reserves its whole budget before the first call; a
  refused reservation makes zero requests. Reservations are shared across processes with
  a renewable lease.
- **Privacy:** read-only scope by default; tokens outside the repository; logout revokes
  and deletes token, state, cache and proposals, and reports whether deletion was verified.
- **Untrusted metadata:** titles and descriptions are data, never instructions; a
  prompt-injection test proves metadata cannot approve a playlist.
- **Testing:** 1,050 offline tests, CI with secret scanning and skill/brain/ADR validation,
  and a scheduled live test with a fixed quota budget.
- **Defects found live and fixed:** D-01/D-02 (discovery), D-07 (disabled API message),
  D-08 (revoked grant crashed personal tools). See the [defect log](defect-log.md).

## 4. Honest limits to state (1 minute)

- No live playlist write yet; it waits for a verified human confirmation dialog.
- Human review and evaluator sign-off are recorded per owner, not by the AI assistant.
- Metadata only: no transcripts, watch history, scraping or downloads.

## 5. Likely questions

| Question | Short answer |
|---|---|
| Why not use watch history? | The API does not provide it, and the SRS excludes it. |
| What if two clients run at once? | They share one quota file; reservations cannot overspend. |
| What if access is revoked? | Tools return `expired_access` and the account is marked revoked (D-08). |
| How is similarity computed? | TF-IDF and cosine similarity over titles, descriptions and tags, with reasons. |
