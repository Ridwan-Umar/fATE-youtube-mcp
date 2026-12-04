# local-check report

- Run at: 2026-12-04T15:52:19+00:00
- Commit: 71f567d
- Platform: Windows-11-10.0.26200-SP0; Python 3.12.16
- Result: 9 passed, 0 failed, 1 skipped

| Step | Status | Seconds | Detail |
|---|---|---|---|
| environment | PASS | 2.7 |  ~ youtube-mcp==0.1.0 (from file:///C:/Users/Ridwan%20umar/Downloads/se_project_final/fATE-youtube-mcp) |
| build | PASS | 3.5 | .gitignore, youtube_mcp-0.1.0-py3-none-any.whl, youtube_mcp-0.1.0.tar.gz |
| lint | PASS | 0.2 | All checks passed! |
| format | PASS | 0.1 | 180 files already formatted |
| tests | PASS | 31.4 | 1031 passed, 5 skipped in 29.07s |
| repository | PASS | 0.3 | [secrets] 211 examined, 0 error(s), 0 warning(s); [skills] 5 examined, 0 error(s), 0 warning(s); [brain] 33 examined, 0 error(s), 0 warning(s); [adrs] 5 examined, 0 error(s), 0 warning(s) |
| examples | PASS | 24.1 | 9 examples ran |
| server | PASS | 4.1 | youtube-mcp 0.1.0 started; 0 tools without credentials; guide read; quota 10000/10000 units available; process exited with code 0 after stdin closed |
| fixture-tool | PASS | 3.0 | get_video_summary(fATEvid0001) returned a metadata summary (fixture data); process exited with code 0 after stdin closed |
| live-tool | SKIPPED | 0.0 | no --live-video-id given; live YouTube behaviour not checked |

Fixture steps use synthetic data. A SKIPPED live step means live YouTube behaviour
was not checked by this run.
