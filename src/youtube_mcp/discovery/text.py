"""Prepare available video metadata for scoring without guessing missing information."""

from youtube_mcp.discovery.contracts import TextDocument
from youtube_mcp.models import Video

# Common English function words and link fragments. They are still scored (the scorer uses
# no stop-word list); they are only kept out of search queries and match explanations.
FUNCTION_WORDS = frozenset(
    "a about all also an and are as at be by can for from has have how in into is it its "
    "more of on or our the their this to us we what with you your".split()
)
LINK_FRAGMENTS = frozenset({"http", "https", "www", "com", "org", "net", "youtu", "be"})


def is_explanation_noise(term: str) -> bool:
    """True for numeric-only terms, function words and link fragments."""
    folded = term.casefold()
    return term.isdigit() or folded in FUNCTION_WORDS or folded in LINK_FRAGMENTS


def video_to_document(video: Video) -> TextDocument:
    """Join title, description and tags, preserving their order and repeated terms.

    Whitespace is collapsed. Other preprocessing belongs to the scorer. Channel
    names, popularity, durations and language are not relevance evidence here.
    This helper does not filter eligibility, resolve references or call a provider.
    """
    parts = (video.title, video.description, *(video.tags or ()))
    text = " ".join(" ".join(part.split()) for part in parts if part and part.strip())
    return TextDocument(item_id=video.id, text=text)
