"""Stable error categories shared by the provider and feature modules (SRS 3.4)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ErrorCategory(StrEnum):
    """The categories named in SRS 3.4. Values are part of the tool output contract."""

    INVALID_INPUT = "invalid_input"
    UNAVAILABLE_ITEM = "unavailable_item"
    AUTHORISATION_REQUIRED = "authorisation_required"
    EXPIRED_ACCESS = "expired_access"
    INSUFFICIENT_SCOPE = "insufficient_scope"
    CHANNEL_REQUIRED = "channel_required"
    QUOTA_EXCEEDED = "quota_exceeded"
    RATE_LIMITED = "rate_limited"
    INSUFFICIENT_DATA = "insufficient_data"
    UNSATISFIED_CONSTRAINTS = "unsatisfied_constraints"
    PARTIAL_CREATION = "partial_creation"


class ErrorInfo(BaseModel):
    """Model-visible error. Never place tokens or credentials in these fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: ErrorCategory
    message: str = Field(min_length=1)
    recovery: str = Field(min_length=1)


class YouTubeMcpError(Exception):
    """Raised by any module to report a defined failure."""

    def __init__(self, category: ErrorCategory, message: str, recovery: str) -> None:
        self.info = ErrorInfo(category=category, message=message, recovery=recovery)
        super().__init__(f"{category.value}: {message}")
