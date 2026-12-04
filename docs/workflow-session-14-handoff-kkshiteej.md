# Current team handoff — final submission, 4 December 2026

**Submission deadline: today, end of day (Asia/Calcutta), as stated by Ridwan.**
This is the one current handoff. The historical filename is retained for links.

## Person 2 checkpoint

Ridwan's seven implementation responsibilities are delivered. Codex reviewed the
2 December discovery changes, ran the 301-test discovery suite, recorded both
fixture demonstrations and measured the existing benchmark on this machine.
The [Person 2 submission guide](person-2-submission.md) contains the checklist,
review findings, reproducible commands, retrospective and presentation sequence.

Branch: `ridwan/final-acceptance`, based on main `71f567d`.
Commit `7a1f644` contains the final Person 2 evidence and corrected contracts.
This update is documentation/evidence only; no shared runtime interface changed.
Integrate this branch through the reviewed PR process.

The previous handoff incorrectly called Session 20 changes uncommitted.
They are already on main: channel preflight `ca6b2d9`, discovery fixes `acd5f81`,
live workflow `c09fce6`, logout explanation `c26171e`, and evidence `a74f7ac`.
This establishes publication, not proof of a human code review.

## Person 1 checkpoint (Kkshiteej, 4 December)

Merged through PRs #15, #17, #18 and #19. Two infrastructure items that needed no
credentials are closed, and the live OAuth gates were run on the evening of 4 December.

- **Cross-process quota reservations.** Open reservations are now rows in `quota.sqlite3`,
  checked and inserted in one `BEGIN IMMEDIATE` transaction, so several server processes on
  one data directory share one budget. A 15-minute lease, renewed by every charge, frees the
  holds of a crashed process. 8 new tests, including four real interpreters racing for a
  10-unit budget (exactly 10 granted). [Quota persistence](provider-writes-and-quota.md#persistence-and-daily-reset)
- **`local-check --live-account <name>`.** One command for the live OAuth demonstration: it
  starts the real server for the authorised account and calls `analyse_engagement` and
  `recommend_videos`, reporting counts and statuses only.
- local-check on this branch: 9 PASS, 0 FAIL, 2 SKIPPED (both live steps: no credentials in
  this session); **1,042 tests passed, 5 live skipped**.
- Live public re-run on this branch (API key from the environment only): `live-tool` PASS
  for `rfscVS0vtbw`, and `pytest -m live tests/live` **5 passed** within the fixed
  40-unit / 3-search budget.
- **Live OAuth (16:57 UTC):** read-only consent for `main`, then `live-personal` PASS:
  `analyse_engagement` (59 unique videos, sources truncated and disclosed) and
  `recommend_videos` (5 ranked). It found defect D-07 (disabled API reported as an item
  refusal), now fixed. [Live OAuth evidence](evidence/live-oauth-2026-12-04.md).
  Runbook steps 1–3 are done; 4–6 remain.

### Late 4 December live results

Refresh without a browser, remote revocation and verified disconnect passed live; the run
found and fixed D-08 (revocation crashed the personal tools). A live consent denial was not
recorded and is the one OAuth item left; it is covered offline. `main` was signed in again
read-only afterwards. [Live OAuth evidence](evidence/live-oauth-2026-12-04.md)

### Availability after 4 December

Kkshiteej cannot commit or push after 4 December 2026. Anything left in the Person 1
column below needs a teammate to carry it out with the team's own test account and OAuth
client; the runbook below is written so that anyone can follow it. All Person 1 code is
merged, and no Person 1 change is pending review outside the open pull requests.

### Runbook for the Person 1 live gates

Steps 1–5 were completed on 4 December (only the denial in step 2 was not recorded live).
Step 6 and a live denial remain for a teammate.

1. Google Cloud: OAuth consent screen (External, Testing), add the test user, create a
   Desktop OAuth client, store its JSON outside the repository, set
   `YOUTUBE_MCP_CLIENT_SECRETS` to it ([setup](setup.md#3-personal-access-oauth)).
2. `uv run youtube-mcp-auth login main` → approve in the browser → `status` shows
   `authorised`. Also try denying once to record the `denied` state.
3. `uv run --locked python scripts/local_check.py --only live-personal --live-account main --report live-personal.md`
   → add the report to `docs/evidence/` (it contains counts only).
4. Refresh: run step 3 again after the access token's hour has passed; it must succeed
   without a browser.
5. `uv run youtube-mcp-auth logout main` → `"verified": true`; step 3 must now fail with an
   authorisation error. Then check the app is gone from the test user's Google account
   permissions page.
6. With Aditya: choose the client, check its confirmation UI (approve/decline/cancel), only
   then `login main --write` and `YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true` for one private
   playlist.

## Checks and honest limits

On 4 December Codex verified main in a clean local clone and reran the checks
after fixing the reclaimed quota lease on Srijan. The updated branch passed
1,046 tests, all nine examples, the build, both stdio checks and strict repository
validation. Five credential-dependent tests were skipped. [Final local check](evidence/srijan-final-local-check.md)

- Ridwan's earlier checkpoint: **1,031 tests passed, five live tests skipped**; build, lint,
  format, nine examples and both stdio checks passed.
  [Combined check report](evidence/ridwan-final-local-check.md).
- Person 2 suite: **301 passed**. All three owned tools succeeded in the SDK
  fixture demo. [Captured outputs](evidence/ridwan-demo-2026-12-04.json).
- Five warm-ups / 100 runs / 100 preloaded candidates: **100/100 ranking runs
  below 2 s**, p95 0.006187 s. Validation/quota: **100/100 below 0.5 s**.
- Actual machine: Intel i7-13650HX, **16 GB**, Windows 11 / Python 3.12.16.
  [Hardware and timing record](evidence/ridwan-performance-2026-12-04.json).
  Ridwan reported TA approval to use this 16 GB machine on 4 December.
  [Approval record](evidence/reference-hardware-approval.md): NFR-P1 passes under
  the approved hardware exception; no repeat on an 8 GB machine is required.
- Public live reads were demonstrated by Kkshiteej on 2 December.
  [Original live evidence](evidence/live-public-2026-12-02.md).
  No credentials were configured for a new live run in Ridwan's final session.
- All five skill definitions and local brain/ADR/secret checks pass. Ten actual
  ingestion notes remain mapped to their sources; synthetic evaluations do not
  count toward that total. AI self-review is not a human evaluator signature.

## Remaining work for final team acceptance

| Owner | Required next action |
|---|---|
| Aditya (Kkshiteej unavailable after 4 Dec) | Verify the chosen client's exact-proposal confirmation UI (approve/decline/cancel), then demonstrate an explicitly approved private playlist and record actual outcomes. Keep writes disabled until the UI gate is verified. Channel-eligibility code is already implemented. |
| Srijan (Kkshiteej unavailable after 4 Dec) | Read-only consent, both personal tools, token refresh, revocation and verified disconnect passed over stdio on 4 December. Show both tools in the selected client, including period coverage, and record one live consent denial. [Live results](evidence/live-oauth-2026-12-04.md) |
| Srijan | Demonstrate `brain-query` visibly in the chosen client. |
| Human teammate/reviewer | Review the Person 2 submission and ingestion evidence and record the real evaluator's name/date/findings. Do not sign on behalf of a person who has not reviewed it. |
| Everyone | Complete the selected-client Stage 4 presentation, requirement/issue/PR links, and stage-review confirmation. The submission tag `v1.0.0` (commit `07f76e9`) was pushed on 4 December. Use each owner's evidence; disclose unfinished acceptance instead of claiming full completion. |

The [SRS matrix](srs-traceability.md) remains the team checklist. All five skills
are due by final submission: ingestion/refinement have recorded evaluations;
query and video-to-playlist still require the chosen-client demonstration,
and local-check should be shown in the final environment. No further Person 2
coding task was identified in this bounded review. Performance acceptance is
complete under the hardware exception. Human review and team presentation
obligations cannot be replaced by an AI-authored sign-off.

For review history: [Person 1 evidence](evidence/kkshiteej-acceptance.md),
[Person 3 evidence](evidence/srijan-personalisation.md),
[playlist evaluation](video-to-playlist-evaluation.md), and
[Person 2 final package](person-2-submission.md).
