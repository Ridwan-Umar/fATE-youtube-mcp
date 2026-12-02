# Video to playlist skill evaluation

## Evaluation record

- **Requirement:** SRS SK-5, AT-05, AT-06, FR-5.1–FR-5.10, NFR-SA1 and NFR-S2.
- **Task/branch:** Person 4 playlist completion, `aditya/playlist-creation`.
- **Evaluator:** Codex-assisted offline test run; human review remains pending.
- **Environment:** Python 3.12, locked dependencies, synthetic YouTube metadata and fake provider.
- **Live client/API:** Not run. The in-process elicitation callback is scripted; it is not evidence
  that a real client displays the proposal to a human.

| Scenario and test | Expected result | Actual result | Status |
|---|---|---|---|
| Public metadata proposal through MCP: `test_playlist_proposal_and_creation_tools_work_through_mcp` | Search and lookup are charged, hard constraints select eligible ordered items, retrieval coverage and exact proposal return | MCP tool created a private proposal from bounded fake metadata and returned coverage, selected item and proposal version over legacy and 2026-07-28 protocol flows | Pass, offline |
| Invalid seed constraints: `test_invalid_seed_constraints_are_rejected_before_any_provider_call` | Reject malformed constraints before metadata reads | Tool returned `invalid_input`; the fake recorded no provider calls | Pass, offline |
| Revision and cancellation invalidation: `test_revision_and_cancellation_invalidate_prior_creation_requests` | A stale or cancelled version cannot ask for approval or write | Stale create and cancelled create returned `invalid_input`; the scripted approval callback was never called and the fake recorded no writes | Pass, offline |
| Proposal versioning and cancellation: `tests/playlists/test_proposals.py` | A revision invalidates stale versions; cancellation prevents later edits | Store tests cover immutable revisions, account isolation and final cancellation state | Pass, offline |
| Declined elicitation: `test_declining_mcp_confirmation_makes_no_write` | No provider call for a write | Tool returned `not_confirmed`; the fake recorded only public search and metadata lookup under both protocol flows | Pass, offline |
| Default server gate: `test_write_tools_are_not_registered_by_default` | Proposal/status tools are available; create and resume tools are absent | Both write tools were absent unless the operator explicitly enabled them | Pass, offline |
| Full creation plan refusal: `test_insufficient_full_plan_makes_zero_provider_calls` | Refuse the workflow before provider calls | No provider calls were recorded | Pass, offline |
| Uncertain create, marker readback and fresh resume approval: `test_timeout_after_create_is_reconciled_then_resume_requires_fresh_approval` | Do not repeat create; reconcile the marker; ask again before remaining inserts | One create call was made; the fake readback found the exact marker and the resumed insert completed after a second approval request | Pass, offline |
| Partial creation over current protocol: `test_resuming_partial_creation_requires_a_second_confirmation_and_writes_remaining_item` | Ask again before retrying a definite failed insertion; do not repeat playlist creation | The partial state was returned; a second elicitation preceded the one remaining insertion, and create was called once | Pass, offline |
| Partial/uncertain insert recovery: `test_uncertain_insert_after_effect_is_reconciled_without_duplicate` | Exact ordered readback records the item once; later work requires fresh approval | Readback reconciled the first item and the remaining item was inserted once after a new approval | Pass, offline |
| Manual inspection lock: `test_manual_inspection_state_cannot_be_resumed` | Conflicting remote item state remains manual and performs no further write | Resume returned the saved manual state without another provider call or elicitation | Pass, offline |
| Write-scope preflight: `test_missing_write_scope_stops_before_creation_provider_calls` and `test_missing_write_scope_preflight_fails_closed_before_provider_calls` | Missing write scope causes no YouTube API call | The MCP result returned `insufficient_scope`; no creation read or write was made. A missing preflight configuration also failed closed | Pass, offline |
| Channel-eligibility preflight (2 Dec 2026): `test_account_without_a_channel_reaches_no_write`, `test_account_with_a_channel_passes_the_preflight_and_creates` and MCP `test_account_without_a_channel_gets_channel_required_and_no_write` | A Google account without a YouTube channel (TQ-4 `youtubeSignupRequired`) reaches no write and leaves no progress | `get_own_channel` raised `channel_required` with channel-creation recovery text; it was the only call after approval, no remote effect, no creation record, 1 unit charged and the rest released. An account with a channel passed the check before `create_playlist` | Pass, offline |
| Metadata cannot grant consent (2 Dec 2026): `test_metadata_instructions_cannot_bypass_human_confirmation` | Title/description text claiming prior approval or asking for public privacy changes nothing | The proposal stayed private, the human was still asked once, and declining made no write | Pass, offline |
| Disconnect deletion: `test_disconnect_deletes_proposals_and_creation_progress`, `test_failed_proposal_deletion_is_reported_and_blocks_reuse` and `test_retry_after_failed_deletion_verifies_and_unblocks` | Delete proposals, saved progress and cache; failed purge blocks reauthorisation until retry succeeds | Successful purge removed a completed creation record and proposal; injected failure set a persistent block; a later successful logout removed the block | Pass, offline |

The automated flow meets the tested offline scenarios. Write-scope preflight is now verified
before the creation service's YouTube calls. Channel eligibility is now checked with
`channels.list mine=true` inside the creation reservation (offline; not yet run against a real
account).
The SDK protocol path is covered, but human verification is incomplete: no real client was used to
establish that elicitation requires a person. A real OAuth account, YouTube read-after-write timing,
and live write behavior remain unverified. Keep
`YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES` false until a selected client is manually checked against the
exact proposal display and approval interaction.
