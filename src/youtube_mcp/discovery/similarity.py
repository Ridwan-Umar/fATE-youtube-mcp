"""Stateless, bounded TF-IDF/cosine scoring over caller-supplied metadata."""

from collections.abc import Sequence

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS
from youtube_mcp.discovery.contracts import SimilarityScore, TextDocument
from youtube_mcp.discovery.text import is_explanation_noise
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError


class TfidfMetadataScorer:
    """Implement MetadataScorer without storing a fitted corpus between calls.

    Scores are relative to this call's query and usable candidates. They are not
    probabilities or calibrated relevance thresholds. See the scoring contract
    for caller-owned filtering, deduplication, coverage and result limits.
    """

    def score(self, query: str, candidates: Sequence[TextDocument]) -> tuple[SimilarityScore, ...]:
        """Return scored candidates by descending score/ID, then unscored IDs."""
        if not isinstance(query, str) or not query.strip():
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                "A nonblank text query is required.",
                "Supply a topic or available seed/profile metadata.",
            )
        if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                "Candidates must be a sequence of TextDocument objects.",
                "Prepare a list or tuple of metadata documents.",
            )
        if len(candidates) > MAX_CANDIDATE_VIDEOS:
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                f"At most {MAX_CANDIDATE_VIDEOS} candidates may be scored in one call.",
                "Bound candidate retrieval before scoring.",
            )

        documents = tuple(candidates)
        seen: set[str] = set()
        for document in documents:
            if not isinstance(document, TextDocument) or not document.item_id.strip():
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "Every candidate needs a TextDocument with a nonblank ID.",
                    "Use the shared text-document model and canonical item IDs.",
                )
            if document.item_id in seen:
                raise YouTubeMcpError(
                    ErrorCategory.INVALID_INPUT,
                    "Candidate IDs must be unique within a scoring call.",
                    "Deduplicate IDs and resolve conflicting metadata before scoring.",
                )
            seen.add(document.item_id)

        # All fitted state is request-local, so neither accounts nor threads share a corpus.
        vectorizer = TfidfVectorizer(
            lowercase=True,
            strip_accents=None,
            analyzer="word",
            token_pattern=r"(?u)\b\w\w+\b",
            ngram_range=(1, 1),
            stop_words=None,
            norm="l2",
            use_idf=True,
            smooth_idf=True,
            sublinear_tf=False,
        )
        analyse = vectorizer.build_analyzer()
        query_terms = set(analyse(query))
        if not query_terms:
            raise YouTubeMcpError(
                ErrorCategory.INSUFFICIENT_DATA,
                "The query contains no usable metadata terms.",
                "Provide words with at least two word characters.",
            )

        usable: list[TextDocument] = []
        matched_terms: dict[str, list[str]] = {}
        results: list[SimilarityScore] = []
        # Canonical corpus order also makes fitting independent of provider/search order.
        for document in sorted(documents, key=lambda item: item.item_id):
            terms = set(analyse(document.text))
            if not terms:
                results.append(
                    SimilarityScore(
                        item_id=document.item_id,
                        score=None,
                        reason="Insufficient evidence: no usable metadata terms.",
                    )
                )
            else:
                usable.append(document)
                matched_terms[document.item_id] = sorted(query_terms & terms)

        if usable:
            matrix = vectorizer.fit_transform([query, *(document.text for document in usable)])
            scores = cosine_similarity(matrix[1:], matrix[:1]).ravel()
            vocabulary = vectorizer.vocabulary_
            query_row = matrix[0].toarray().ravel()
            for row, (document, score) in enumerate(zip(usable, scores, strict=True), start=1):
                document_row = matrix[row]
                # Explain with the terms that contribute most to this cosine score. Topical
                # words come before numbers (such as description timestamps), function words
                # and link fragments; alphabetical order breaks exact ties deterministically.
                # Scores are unaffected.
                terms = sorted(
                    matched_terms[document.item_id],
                    key=lambda term: (
                        is_explanation_noise(term),
                        -float(query_row[vocabulary[term]] * document_row[0, vocabulary[term]]),
                        term,
                    ),
                )
                reason = (
                    f"Matching metadata terms: {', '.join(terms[:3])}."
                    if terms
                    else "No shared metadata terms with the query."
                )
                results.append(
                    SimilarityScore(
                        item_id=document.item_id,
                        # Bound only numerical round-off; retain precision for ordering.
                        score=max(0.0, min(1.0, float(score))),
                        reason=reason,
                    )
                )

        return tuple(
            sorted(
                results,
                key=lambda result: (
                    result.score is None,
                    -result.score if result.score is not None else 0.0,
                    result.item_id,
                ),
            )
        )
