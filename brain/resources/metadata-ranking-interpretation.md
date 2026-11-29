---
title: Interpreting metadata TF-IDF similarity
author: Ridwan Umar (with AI assistance)
date: 2026-11-29
type: research
source:
  - https://scikit-learn.org/stable/modules/feature_extraction.html#text-feature-extraction
  - https://scikit-learn.org/stable/modules/generated/sklearn.metrics.pairwise.cosine_similarity.html
related_requirements: [FR-1.3, FR-1.4, FR-2.2, FR-2.3, NFR-P1]
---

# Interpreting metadata TF-IDF similarity

TF-IDF weights term occurrence using document frequency in a fitted corpus. Our existing
scorer fits each seed and candidate set independently, so changing the candidate corpus can
change a score even if one video's text stays unchanged. Do not compare scores across runs
as if they were calibrated probabilities.
[Text feature extraction](https://scikit-learn.org/stable/modules/feature_extraction.html#text-feature-extraction)

Cosine similarity is a normalized dot product. On the nonnegative TF-IDF vectors used here,
positive overlap supports a lexical match; it does not demonstrate factual or teaching quality.
[Cosine API](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.pairwise.cosine_similarity.html)

Project decisions: use canonical corpus order and canonical ID ties, keep the fitted model
request-local, and distinguish missing/unusable text (`None` score) from usable text with
zero overlap. Channel documents concatenate descriptions and bounded video metadata, with
no name/popularity features. More repeated words or longer descriptions can influence
weights; no semantic understanding or equal field weighting is claimed.

The benchmark reports fixed fixtures, five warm-ups and 100 scoring runs. Hardware and
live latency must be verified separately before claiming SRS performance acceptance.
See [scoring contract](../../docs/discovery-scoring-contract.md),
[benchmark](../../scripts/benchmark_discovery.py), and [[channel-discovery-session]].
