# Live public-read evidence — 2 December 2026

- **Scope:** First live YouTube Data API v3 requests made by the project. Public reads only
  (FR-1, FR-2 and summaries), TQ-3 through the MCP interface, TQ-4 negative inputs, TQ-5
  scheduled live tests and TQ-6 quota accounting.
- **Evaluator:** Kkshiteej, with an AI coding assistant. Human review pending.
- **Environment:** Windows 11 (10.0.26300), AMD Ryzen 7 7840HS, 16 GB RAM, Python 3.12.13,
  locked dependencies. This is a development laptop, **not** the 8 GB reference machine.
- **Credentials:** one API key restricted by the owner, supplied through the
  `YOUTUBE_API_KEY` environment variable only. No OAuth, no account data, no writes. The key
  is not stored in the repository, logs or this record.
- **Public inputs:** video `rfscVS0vtbw` (freeCodeCamp.org, "Learn Python - Full Course for
  Beginners"), handle `@freecodecamp`. Both are public; results change as YouTube changes.

## Results

| Check | How | Result | Status |
|---|---|---|---|
| Full `local-check` with live step | `uv run --locked python scripts/local_check.py --live-video-id rfscVS0vtbw` | All 10 steps PASS (final run): 1,031 tests passed and 5 live tests skipped, 9 examples, stdio server, fixture tool, **live `get_video_summary` returned `rfscVS0vtbw`**; process exited 0 | Pass |
| Scheduled live suite (TQ-5) | `YOUTUBE_MCP_LIVE_TESTS=1 uv run --locked pytest -m live tests/live` | 5 passed in 7.1 s within the fixed 40-unit / 3-search budget | Pass |
| Summary | `get_video_summary` | Title, channel, 16,012 s duration, declared language `en`; limitations state that the video was not watched and no transcript was used. 0.34 s | Pass |
| FR-1 through MCP stdio | `find_similar_videos` with a watch URL, limit 3 | `ranked`, 3 results, scores 0.410/0.397/0.391, seed excluded. 1.95 s | Pass |
| FR-1 service, 50 candidates | `VideoDiscoveryService.find_similar_videos(limit=5, max_candidates=50)` | 49 candidates scored after seed exclusion, 5 returned (all Python beginner courses). Warnings disclosed truncated search and missing tags (12) and languages (10). About 1.1 s | Pass |
| FR-2 through MCP stdio | `find_similar_channels` with `https://www.youtube.com/@freecodecamp`, default limits | `ranked`, 3 results. 14.2 s, inside the 60 s tool deadline | Pass |
| TQ-4 malformed ID | `get_video_summary("dQw4w9WgXcQx")` (12 characters) | `invalid_input`, no request | Pass |
| TQ-4 deleted/unknown video | `find_similar_videos("fATEmissin0")` | `unavailable_item` | Pass |
| TQ-6 quota accounting | Project ledgers around the service calls | Summary + 50-candidate similar videos + 5-candidate similar channels = **16 units and 2 search calls** charged locally, all within the planned reservations | Pass |
| Personal tools without OAuth | `tools/list` with only an API key | Personal and proposal tools are registered; `create_playlist` and `resume_playlist_creation` are absent because writes are disabled | As designed |

## Defects found live and fixed in this session

1. **Channel search starved by a long query.** The FR-2 query used the first 12 seed tokens,
   for example "Learn math programming and computer science for free 501 tax exempt charity
   We also". Live `search.list type=channel` returned 2 IDs for it, one of them the seed,
   so only 1 candidate was ranked. The six-term topical query "learn math programming
   computer science free" returned 5. The query now keeps the first six distinct terms and
   skips numbers, function words and link fragments. On the next run the service ranked 4
   candidates instead of 1.
   `discovery/channels.py::channel_search_query`,
   `tests/discovery/test_channels.py::test_channel_search_query_keeps_distinct_topical_terms`.
2. **Meaningless match explanations.** Reasons listed the alphabetically first shared terms,
   which were description timestamps ("00, 03, 04") or "and, in, to". Reasons now list the
   terms that contribute most to the cosine score, ahead of numbers, function words and link
   fragments. Scores and ordering did not change. Live reasons became, for example,
   "python, course, tutorial". `discovery/similarity.py`, two new tests in
   `tests/discovery/test_similarity.py`.

## Not verified here

- OAuth consent, refresh, revocation; likes, subscriptions, own playlists; `get_own_channel`
  against a real account with and without a channel.
- Any playlist write, and the human confirmation UI of a real MCP client.
- Performance on the 8 GB reference machine. Informational offline benchmark on this laptop:
  100-candidate scoring p95 0.0067 s, maximum 0.0072 s, all 100 runs ≤ 2 s
  (`scripts/benchmark_discovery.py`).
- Google-side quota usage. The project ledger is local; the Cloud Console view was not
  checked.
