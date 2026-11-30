# ADR-003 • Personal interest profiles and saved-video evidence

**Status** Proposed for team review · **Owner** Srijan Gupta with AI assistance · **Date** 30 November 2026

## Decision

Use a single account-bound in-memory snapshot for each tool invocation. Treat a video ID as one interest across fetched likes and owned playlists. Prefer the first usable liked record, then the first playlist record. Exclude unavailable IDs. Each distinct subscribed channel contributes its actual channel metadata to recommendations and a separate subscription count to analysis. These rules let both tools describe the same population. [Profile weighting](../../brain/resources/personal-profile-weighting.md).

Rank candidates locally using the shared TF-IDF scorer. Search an explicit public topic when supplied. Otherwise translate recognised vocabulary to one predefined broad label. With no matching label, request a topic. This limits disclosure to the selected label, at the cost of missing some interests and languages. Raw private titles, descriptions and account IDs never become generated search strings. [Scoring interpretation](../../brain/resources/metadata-ranking-interpretation.md).

Calculate durations over known values after deduplication. Compare distinct observed video IDs per period using addition timestamps from currently visible playlist items. Preserve missing timestamps and missing durations as separate counts. Require a dated eligible observation in each period before publishing a delta. A true zero and missing historical coverage cannot be distinguished here. [Denominators](../../brain/resources/saved-video-statistics.md) and [date evidence](../../brain/resources/playlist-addition-evidence.md).

## Consequences and verification

The case of one video in both periods demonstrates why overall deduplication and per-period deduplication need different keys. Historical deletion can change the result. This service retains no observation history. The shared provider may cache current metadata under its existing retention policy.

Both MCP adapters resolve the active account server-side, reserve quota and verify read scope before accessing any cached or uncached personal records. Fixture, scripted provider and stdio results are recorded in the [acceptance evidence](../evidence/srijan-personalisation.md). A live read-only client demonstration and teammate sign-off remain open.
