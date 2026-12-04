# fATE project brain

Use [brain-ingest](../skills/brain-ingest/SKILL.md) with the
[research-note template](templates/research-note.md) to capture new evidence.
`inbox/` holds unresolved intake, `projects/` bounded deliverables, `areas/`
ongoing responsibilities, `resources/` reusable research and `archive/` inactive
material. See [the activity log](log.md) for actual ingestion runs.

## Projects

- [[person-2-final-review]] records the final discovery review, submission guide,
  measured performance and external acceptance gaps on 4 December.

- [[channel-discovery-session]] records Ridwan's bounded channel discovery and MCP adapter.

- [[video-discovery-session]] records Ridwan's video-summary and discovery MCP work.
- [[infrastructure-final-session]] records Kkshiteej's disconnect deletion, CI validators and local-check work.
- [[live-integration-session]] records the first live public reads, the channel-eligibility preflight and the TQ-5 live workflow.

- [[playlist-selection-session]] records Aditya's Day 1 preview work.
- [[playlist-proposal-lifecycle-session]] records Aditya's Day 2 proposal storage and design review.
- [[playlist-creation-orchestration-session]] records Aditya's playlist tools, creation/recovery integration and remaining client verification.

- [[personalisation-session]] records Srijan's personal tools, acceptance fixtures and skill evaluations.

## Resources

### Ingestion batch of 30 November 2026

- [[youtube-part-and-fields]] — How can discovery request only the metadata it needs?
- [[youtube-page-token-navigation]] — What signals that another API result page can be requested?
- [[caption-download-permission-boundary]] — Can a public video URL alone authorise downloading its captions?
- [[video-category-localisation]] — How should category identity be distinguished from a displayed category label?
- [[channel-statistic-precision]] — Are displayed subscriber and uploaded-video counts exact, complete popularity measures?
- [[video-embedding-status-limits]] — Does an embeddable flag guarantee playback everywhere?
- [[youtube-ui-language-catalogue]] — Can the supported application-language catalogue verify a video's spoken language?
- [[youtube-error-reason-classification]] — Can every HTTP 403 be treated as an exhausted quota?
- [[mcp-tool-error-channels]] — How does MCP distinguish a failed operation from an invalid protocol request?
- [[mcp-resource-context-behaviour]] — Does exposing a resource guarantee that the client automatically reads it?

Source-to-output records: [ten-source ledger](../docs/evidence/brain-ingest-inputs.json).

### Earlier research

- [[personal-profile-weighting]] documents how video and subscription metadata contribute to ranking.
- [[saved-video-statistics]] defines the sample for counts and medians.
- [[playlist-addition-evidence]] documents the event used for period comparisons.
- [[channel-references-and-sampling]] records channel resolution and upload sampling decisions.
- [[metadata-ranking-interpretation]] explains corpus-relative lexical scores and limitations.

- [[video-metadata-retrieval]] records bounded API retrieval and local quota accounting.

- [[playlist-audio-language]] summarizes strict spoken-language matching for playlist selection.
- [[mcp-human-confirmation]] records the MCP elicitation check and its client-verification limit.
- [[playlist-write-reconciliation]] records marker evidence for uncertain playlist creation.
- [[mcp-stdio-provider-boundary]] records the stdio stdout rule, shutdown order and provider boundary.
- [[oauth-scopes-and-revocation]] records desktop OAuth, Testing-mode expiry and deletion after revocation.
- [[youtube-quota-and-cache-policy]] records quota buckets, conservative charging and cache retention.
