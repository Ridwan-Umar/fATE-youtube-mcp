# Defect log

Significant defects and their regression tests (SRS TQ-8, Stage 3). Earlier defects were
recorded in session notes; they are listed here with links so there is one index. Add a
row for every significant defect, with the regression test that would catch it again.

| ID | Found | Area (owner) | Defect | Fix | Regression test |
|---|---|---|---|---|---|
| D-01 | 2026-12-02, live run | Channel discovery (Ridwan) | A 12-token channel search query ("…for free 501 tax exempt charity We also") returned 2 channel IDs live, so only 1 candidate was ranked | `channel_search_query`: six distinct topical terms, skipping numbers, function words and link fragments | `tests/discovery/test_channels.py::test_channel_search_query_keeps_distinct_topical_terms` |
| D-02 | 2026-12-02, live run | Scoring explanations (Ridwan) | Reasons listed the alphabetically first shared terms, such as timestamps ("00, 03, 04") or "and, the, to" | Order reason terms by their contribution to the cosine score, with noise terms last; scores unchanged | `tests/discovery/test_similarity.py::test_reason_terms_favour_contributing_words_over_timestamp_numbers`, `::test_reason_terms_skip_function_words_and_link_fragments` |
| D-03 | 2026-12-02, SRS audit | Playlist creation (Aditya, Kkshiteej) | No channel-eligibility check before writes (FR-5.7) | `get_own_channel` preflight inside the creation reservation | `tests/playlists/test_creation.py::test_account_without_a_channel_reaches_no_write` and its MCP counterpart in `test_tools.py` |
| D-04 | 2026-11-29 | local-check (Kkshiteej) | A patched test re-ran the whole suite recursively, because `run_steps` bound the step list as a default argument | Look the step list up at call time | `tests/infrastructure/test_local_check.py` ([session note](../brain/projects/infrastructure-final-session.md)) |
| D-05 | 2026-11-29 | Provider (Ridwan, Kkshiteej) | Video ID lookups sent `maxResults`, which Google does not support together with `id` | Omit `maxResults` on ID lookups | `tests/providers/test_youtube_provider.py::test_video_id_lookup_does_not_use_unsupported_max_results_parameter` |
| D-06 | 2026-11-30 | Personalisation (Srijan) | The collector dropped playlist event times during metadata lookup, so periods could not be compared | Keep the events in memory through the lookup | `tests/personalisation/test_personal_tools.py` period cases ([session note](../brain/projects/personalisation-session.md)) |
| D-07 | 2026-12-04, live OAuth run | Provider errors (Kkshiteej) | `403 accessNotConfigured` (YouTube Data API not enabled in the OAuth client's Cloud project) was reported as "YouTube refused access to this item" with advice to choose another item | Map `accessNotConfigured`/`SERVICE_DISABLED` to `authorisation_required` with a message and recovery that name the project setting | `tests/providers/test_youtube_provider.py::test_disabled_api_names_the_project_fix_not_the_item` |
