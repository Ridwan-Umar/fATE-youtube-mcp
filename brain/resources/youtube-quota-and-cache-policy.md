---
title: YouTube quota accounting and cache retention
author: Kkshiteej (with AI assistance)
date: 2026-11-29
type: research
source:
  - https://developers.google.com/youtube/v3/getting-started
  - https://developers.google.com/youtube/v3/determine_quota_cost
  - https://developers.google.com/youtube/terms/developer-policies
related_requirements: [AT-07, AT-09]
---

# YouTube quota accounting and cache retention

**Allocation.** A project gets "100 `search.list` calls, 100 `videos.insert` calls, and
10,000 units per day combined for all other endpoints".
[Getting started](https://developers.google.com/youtube/v3/getting-started)
"The `search.list` and `videos.insert` methods have their own quota buckets"; daily quotas
"reset at midnight Pacific Time". List methods used here cost 1 unit. `playlists.insert` and
`playlistItems.insert` cost 50 each. "each request to retrieve an additional page of
results incurs the estimated quota cost", and "All API requests, including invalid
requests, incur a quota cost of at least one point."
[Quota costs](https://developers.google.com/youtube/v3/determine_quota_cost)

## Project decisions

- Two persistent ledgers per Pacific Time day: units (10,000) and search calls (100). The
  runtime keeps both in `quota.sqlite3`, so a restart does not reset spending.
- A workflow reserves its whole plan, including every page it might fetch, before the first
  call. If the plan does not fit, it makes zero calls. Reservations are taken under a lock,
  so concurrent workflows in one process cannot overspend.
- Failed and invalid requests are still charged, because Google charges them. Charging is
  conservative at method/page bounds; a short or cached response may cost less remotely.
  This is local accounting, not a receipt of Google's actual usage.
- Writes are never retried automatically; an uncertain write consumes its reservation.

**Retention.** Cached metadata lives for 24 hours and is scoped to the account (or to
public data). The developer policies' storage clause (III.E.4) was read only through a
summary. It reportedly limits temporary storage of non-authorised data to 30 calendar days
before refresh or deletion. The 24-hour retention is well inside that, but the clause
should be read verbatim before the final report cites it.
[Developer policies](https://developers.google.com/youtube/terms/developer-policies)

## Open limitations

- ~~Reservation safety is per process.~~ Resolved 4 December 2026: open reservations are
  now rows in `quota.sqlite3`, checked and inserted in one `BEGIN IMMEDIATE` transaction,
  so several server processes on one data directory share one budget. A 15-minute lease,
  renewed by each charge, frees the holds of a crashed process. The lease length is a
  local choice, not a Google rule.
- Actual remote costs were not measured; no live request has been made.

Related: [[mcp-stdio-provider-boundary]], [[oauth-scopes-and-revocation]],
[[video-metadata-retrieval]].
