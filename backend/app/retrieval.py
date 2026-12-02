"""Semantic retrieval with a light lexical re-rank.

Vector search alone handles paraphrase well but under-ranks queries that hinge on
a proper noun or a year ("1965 separation", "Changi"). We therefore blend the
cosine similarity with a cheap lexical overlap score, which is deterministic and
needs no second model. The blend is weighted towards the vector score so that
semantic recall is preserved.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Settings
from .embeddings import Embedder
from .store import Store

TOKEN_RE = re.compile(r"[a-z0-9']+")
STOPWORDS = {
    "the", "a", "an", "of", "to", "and", "in", "on", "for", "is", "was", "were",
    "what", "did", "does", "do", "how", "why", "who", "when", "where", "which",
    "that", "this", "with", "about", "his", "he", "it", "as", "at", "by", "be",
    "are", "from", "or", "if", "not", "but", "they", "we", "you", "i", "say",
    "said", "says", "think", "thought", "view", "views", "believe", "believed",
    "lky", "lee", "kuan", "yew",
}


def tokenise(text: str) -> set[str]:
    """Content terms only: possessives are reduced, then stopwords removed.

    The apostrophe is stripped *before* tokenising so "Yew's" becomes "yew" and
    is caught by the stopword list. Keeping it would leave a guaranteed content
    token in every question about Lee Kuan Yew, which would defeat the refusal
    path entirely.
    """
    cleaned = text.lower().replace("\u2019", "'")
    cleaned = re.sub(r"'s\b", "", cleaned)  # possessive -> base word
    cleaned = cleaned.replace("'", "")
    return {t for t in TOKEN_RE.findall(cleaned) if t not in STOPWORDS and len(t) > 2}


@dataclass
class Retrieved:
    id: str
    text: str
    metadata: dict
    similarity: float
    lexical: float
    score: float


class Retriever:
    def __init__(self, settings: Settings, store: Store, embedder: Embedder) -> None:
        self.settings = settings
        self.store = store
        self.embedder = embedder

    def retrieve(self, question: str, top_k: int | None = None) -> list[Retrieved]:
        k = top_k or self.settings.retrieval_k
        query_vector = self.embedder.embed_query(question)
        # Over-fetch so the lexical blend can promote a chunk the vector pass
        # ranked just outside the cut.
        hits = self.store.query(query_vector, top_k=max(k * 4, 24))

        question_terms = tokenise(question)
        results: list[Retrieved] = []
        for hit in hits:
            meta = hit["metadata"]
            chunk_terms = tokenise(hit["text"])
            overlap = (
                len(question_terms & chunk_terms) / len(question_terms)
                if question_terms
                else 0.0
            )
            # Title/topic matches are strong signals for on-topic passages.
            heading_terms = tokenise(f"{meta.get('title', '')} {meta.get('topic', '')}")
            heading_bonus = 0.05 if question_terms & heading_terms else 0.0

            score = 0.85 * hit["similarity"] + 0.15 * overlap + heading_bonus
            results.append(
                Retrieved(
                    id=str(hit.get("id", "")),
                    text=hit["text"],
                    metadata=meta,
                    similarity=hit["similarity"],
                    lexical=overlap,
                    score=score,
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        return self._diversify(results, k)

    def _diversify(self, ranked: list[Retrieved], k: int) -> list[Retrieved]:
        """Keep the ranking but cap how many chunks one document can contribute.

        Without this, a single long speech can fill every slot and the answer
        looks like it comes from one source when the corpus has several. The cap
        relaxes if there are not enough distinct documents to fill ``k``.
        """
        per_doc: dict[str, int] = {}
        chosen: list[Retrieved] = []
        cap = 2

        for result in ranked:
            doc = str(result.metadata.get("doc_id", ""))
            if per_doc.get(doc, 0) >= cap:
                continue
            chosen.append(result)
            per_doc[doc] = per_doc.get(doc, 0) + 1
            if len(chosen) >= k:
                return chosen

        # Backfill from the documents we capped, best-scoring first.
        for result in ranked:
            if result in chosen:
                continue
            chosen.append(result)
            if len(chosen) >= k:
                break
        return chosen

    @staticmethod
    def best_similarity(results: list[Retrieved]) -> float:
        return max((r.similarity for r in results), default=0.0)

    def is_supported(self, results: list[Retrieved]) -> bool:
        """True when at least one passage clears the relevance floor."""
        return self.best_similarity(results) >= self.settings.min_relevance
