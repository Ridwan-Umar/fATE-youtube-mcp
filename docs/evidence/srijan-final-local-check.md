# local-check report

- Run at: 2026-12-04T17:13:34+00:00
- Commit: b8303be (uncommitted changes)
- Platform: Windows-11-10.0.26300-SP0; Python 3.12.16
- Result: 9 passed, 0 failed, 2 skipped

| Step | Status | Seconds | Detail |
|---|---|---|---|
| environment | PASS | 0.0 | Checked 64 packages in 5ms |
| build | PASS | 2.1 | .gitignore, youtube_mcp-0.1.0-py3-none-any.whl, youtube_mcp-0.1.0.tar.gz |
| lint | PASS | 0.1 | All checks passed! |
| format | PASS | 0.1 | 186 files already formatted |
| tests | PASS | 17.5 | 1046 passed, 5 skipped in 16.28s |
| repository | PASS | 0.3 | [secrets] 219 examined, 0 error(s), 0 warning(s); [skills] 5 examined, 0 error(s), 0 warning(s); [brain] 34 examined, 0 error(s), 0 warning(s); [adrs] 5 examined, 0 error(s), 0 warning(s) |
| examples | PASS | 22.0 | 9 examples ran |
| server | PASS | 2.9 | youtube-mcp 0.1.0 started; 0 tools without credentials; guide read; quota 10000/10000 units available; process exited with code 0 after stdin closed |
| fixture-tool | PASS | 2.8 | get_video_summary(fATEvid0001) returned a metadata summary (fixture data); process exited with code 0 after stdin closed |
| live-tool | SKIPPED | 0.0 | no --live-video-id given; live YouTube behaviour not checked |
| live-personal | SKIPPED | 0.0 | no --live-account given; live OAuth behaviour not checked |

Fixture steps use synthetic data. A SKIPPED live step means live YouTube behaviour
was not checked by this run. Live personal details are counts only.
