# YouTube Video Intelligence MCP Server

A Software Engineering project by **Team fATE** to connect an MCP-compatible AI client to the official YouTube Data API v3.

## Project status

The Software Requirements Specification (SRS) and initial work distribution have been prepared. Implementation has not started. This repository currently provides the project overview and Git ignore rules; the features below are planned, not implemented.

## Planned features

- Summarise a video's available metadata and find similar videos.
- Find similar channels using descriptions and sampled video metadata.
- Recommend videos using authorised likes, subscriptions and playlists.
- Analyse saved interests, including channel/category counts and duration patterns.
- Propose playlists that satisfy topic, duration and language constraints, then create them only after explicit user confirmation.

Summaries and recommendations will be based on available metadata. Watch history, watch-time measurement, scraping and video downloads are outside the project scope.

## Work distribution

| Member | Main responsibility |
|---|---|
| Kkshiteej — Person 1 | MCP server, YouTube provider, OAuth, quota, caching and CI |
| Ridwan — Person 2 | Video summaries, similar videos, similar channels and research ingestion |
| Srijan — Person 3 | Personal recommendations, saved-interest analysis and knowledge workflows |
| Aditya — Person 4 | Playlist constraints, proposals, confirmation and creation recovery |

Each member owns tests and documentation for their portion. The team will agree on shared interfaces and check compatibility throughout development.

## Planned technology

- Python and the official MCP Python SDK.
- Official Google API client and OAuth libraries for YouTube access.
- scikit-learn for metadata similarity.
- pytest for offline tests and Ruff for linting/formatting.
- Local SQLite storage where persistence is required.

Exact dependency versions and setup instructions will be added when the initial environment is tested. There is no runnable server yet.

## Initial development steps

1. Agree on the Python version, shared data models and provider interfaces.
2. Establish the package structure and a fake provider for independent development.
3. Add small, tested increments for each feature.

Credentials, OAuth tokens and real private account data must stay outside the repository. Automated tests will use synthetic fixtures rather than live YouTube requests.
