"""Shared limits for every module (SRS 3.4, FR-5.1, NFR-P2 and 5.5)."""

from typing import Final

MAX_DISCOVERY_RESULTS: Final = 20
MAX_CANDIDATE_VIDEOS: Final = 100
MAX_PERSONAL_SOURCE_ITEMS: Final = 500
MAX_PLAYLIST_ITEMS: Final = 50
MAX_PLAYLIST_DURATION_SECONDS: Final = 24 * 60 * 60
DEFAULT_PLAYLIST_PRIVACY: Final = "private"

# Course budget only. Actual method costs and the separate search limit are
# not recorded here until they have been verified (SRS 5.5).
DAILY_QUOTA_UNITS: Final = 10_000

API_ATTEMPT_TIMEOUT_SECONDS: Final = 10
MAX_SAFE_READ_RETRIES: Final = 2
TOOL_DEADLINE_SECONDS: Final = 60

# Cached metadata is never returned after this age and is purged when found. SRS NFR-S3
# requires deletion or refresh within 30 days; 24 hours is well inside that.
CACHE_RETENTION_SECONDS: Final = 24 * 60 * 60
