# local-check report

- Run at: 2026-11-30T05:57:05+00:00
- Commit: d37a370 (uncommitted changes)
- Platform: Windows-11-10.0.26200-SP0; Python 3.12.16
- Result: 9 passed, 0 failed, 1 skipped

| Step | Status | Seconds | Detail |
|---|---|---|---|
| environment | PASS | 0.5 | Checked 64 packages in 449ms |
| build | PASS | 4.6 | .gitignore, youtube_mcp-0.1.0-py3-none-any.whl, youtube_mcp-0.1.0.tar.gz |
| lint | PASS | 0.2 | All checks passed! |
| format | PASS | 0.1 | 172 files already formatted |
| tests | PASS | 31.8 | 1012 passed in 29.48s |
| repository | PASS | 0.3 | [secrets] 202 examined, 0 error(s), 0 warning(s); [skills] 5 examined, 0 error(s), 0 warning(s); [brain] 32 examined, 0 error(s), 0 warning(s); [adrs] 5 examined, 0 error(s), 0 warning(s) |
| examples | PASS | 26.6 | 9 examples ran |
| server | PASS | 4.6 | youtube-mcp 0.1.0 started; 0 tools without credentials; guide read; quota 10000/10000 units available; process exited with code 0 after stdin closed |
| fixture-tool | PASS | 3.3 | get_video_summary(fATEvid0001) returned a metadata summary (fixture data); process exited with code 0 after stdin closed |
| live-tool | SKIPPED | 0.0 | no --live-video-id given; live YouTube behaviour not checked |

Fixture steps use synthetic data. A SKIPPED live step means live YouTube behaviour
was not checked by this run.
