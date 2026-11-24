import pytest
from pydantic import ValidationError

from youtube_mcp.errors import ErrorCategory, YouTubeMcpError


def test_categories_match_the_srs():
    assert {category.value for category in ErrorCategory} == {
        "invalid_input",
        "unavailable_item",
        "authorisation_required",
        "expired_access",
        "insufficient_scope",
        "channel_required",
        "quota_exceeded",
        "rate_limited",
        "insufficient_data",
        "unsatisfied_constraints",
        "partial_creation",
    }


def test_error_carries_category_message_and_recovery():
    error = YouTubeMcpError(ErrorCategory.INVALID_INPUT, "Malformed video ID.", "Check the link.")

    assert error.info.model_dump(mode="json") == {
        "category": "invalid_input",
        "message": "Malformed video ID.",
        "recovery": "Check the link.",
    }
    assert str(error) == "invalid_input: Malformed video ID."


def test_error_requires_recovery_guidance():
    with pytest.raises(ValidationError):
        YouTubeMcpError(ErrorCategory.INVALID_INPUT, "Malformed video ID.", "")
