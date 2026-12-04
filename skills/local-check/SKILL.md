---
name: local-check
description: Build, lint, test and start the YouTube MCP server locally, call one read-only tool over stdio, stop the process and report every step as PASS, FAIL or SKIPPED. Use before opening or merging a PR, after changing shared contracts, and to record setup or demo evidence.
---

# local-check

Owner: Kkshiteej (Person 1). Runs offline; needs no credentials.

## Run it

```text
uv run --locked python scripts/local_check.py --report local-check-report.md
```

Options:

- `--no-sync`: skip `uv sync --locked` (reported as SKIPPED, not PASS).
- `--only server fixture-tool`: run selected steps; others are reported SKIPPED.
- `--live-video-id <id>`: with `YOUTUBE_API_KEY` set, also call `get_video_summary` on
  the real API once (about 1 quota unit). Without both, the live step is SKIPPED.
- `--live-account <name>`: with `YOUTUBE_MCP_CLIENT_SECRETS` set and the account authorised by
  `youtube-mcp-auth login <name>`, call `analyse_engagement` and `recommend_videos` once each
  through the real server. The report keeps counts and statuses only, never titles or IDs.

Keep reports out of Git unless they are submission evidence. Never paste credentials into
them.

## Steps

| Step | What it proves |
|---|---|
| environment | the locked environment installs |
| build | a wheel and source distribution build (into a temporary directory) |
| lint, format | Ruff passes |
| tests | the offline pytest suite passes |
| repository | no secrets; skill, brain-note and ADR checks pass (`scripts/check_repository.py`) |
| examples | every `examples/*.py` runs |
| server | the real `youtube-mcp` entry point starts with credentials removed, answers `initialize`, lists tools, serves `youtube://guide` and `youtube://quota/status`, and stops |
| fixture-tool | `scripts/fixture_server.py` answers a `get_video_summary` call over stdio on synthetic data, and stops |
| live-tool | optional live call; SKIPPED unless requested and configured |
| live-personal | optional OAuth personal calls; SKIPPED unless requested and configured |

Each server step closes standard input, waits, then terminates and finally kills the
process. It reports which happened and fails if the process survives. A non-JSON line on
standard output fails the step, because stdio servers may write only protocol messages
there ([[mcp-stdio-provider-boundary]]).

## Reading the result

- Exit 0 means no step failed. It does **not** mean SKIPPED steps passed; the summary line
  lists them.
- `fixture-tool` is fixture evidence. Only a PASS on `live-tool` says anything about live
  YouTube behaviour, and only for that one read.
- Record the report's commit, platform, counts and any failures in the evaluation log
  ([docs/evidence/kkshiteej-acceptance.md](../../docs/evidence/kkshiteej-acceptance.md)).

## Failure handling

- `environment` FAIL: every later step is SKIPPED. Fix `uv` or the lockfile first.
- `tests` or `examples` FAIL: the detail shows the last lines of output. Rerun the named
  command to see everything.
- `server` FAIL with "non-protocol output": find the `print` or logging handler writing to
  standard output.
- `repository` FAIL on secrets: remove the value from the file and rotate the credential.
  Rewriting Git history does not un-leak a pushed secret.

Design and limits: [ADR-001](../../docs/adr/001-provider-boundary.md).
