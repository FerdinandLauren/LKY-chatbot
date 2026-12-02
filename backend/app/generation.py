"""Answer generation, citation verification and the offline fallback.

The design rule is simple: **the model proposes, the server verifies.** A claim
is only shown in the "documented" section if the model supplied a quote that is
a verbatim substring of a passage we actually retrieved. Anything that fails
verification is dropped and counted, never displayed.

When no LLM is configured the pipeline still answers, but only by quoting
retrieved sentences verbatim (extractive mode). It never synthesises.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Literal

from .config import Settings
from .llm import LLMClient, LLMError
from .models import AnswerResponse, ChatTurn, DocumentedClaim, SourceOut
from .retrieval import Retrieved, Retriever

MIN_QUOTE_CHARS = 40
MIN_EXTRACTIVE_SENTENCE = 70
# A sentence must cover at least this share of the question's content terms to
# count as a confirmed answer. Measured against the labelled dataset, supported
# and unsupported questions overlap between 0.20 and 0.40, so no threshold is
# perfect: 0.30 withholds 4 of 5 unsupported questions at the cost of flagging
# some paraphrased ones. This is the documented ceiling of extractive mode —
# deciding whether a passage *answers* a question needs a language model.
MIN_EXTRACTIVE_COVERAGE = 0.30
MIN_EXTRACTIVE_TERMS = 2

SYSTEM_PROMPT = """You are the retrieval engine behind "The LKY Perspective", a research tool for studying the documented views of Lee Kuan Yew, Singapore's first prime minister (1959-1990), senior minister (1990-2004) and minister mentor (2004-2011).

You answer ONLY from the evidence passages provided. You are a librarian, not a biographer: you may not add facts, dates, names, numbers or quotations that are not present in the evidence.

Rules, in priority order:
1. Every entry in "documented" must contain a "quote" copied EXACTLY, character for character, from one evidence passage. Do not paraphrase inside "quote". Do not join passages. Do not use ellipses. Keep quotes between 20 and 80 words.
2. "claim" is your short restatement of what that quote shows, in neutral third-person prose ("Lee argued that ...").
3. Put anything that is your own inference, extension to present-day events, or comparison in "interpretation" and open it by making clear it is an inference, not a quotation.
4. If the evidence does not answer the question, set "refused" to true, leave "documented" empty, and explain the gap in "refusal_reason". Do not guess. A refusal is a correct answer.
5. If the evidence only partly answers the question, answer the part that is supported and say what is missing in "uncertainty".
6. Note the date of each passage. Lee's positions changed over six decades; prefer the passage closest to the period the user asks about and say so when two passages disagree.
7. Never claim he said something about an event that happened after his death in March 2015.

Return a single JSON object, no markdown fences, with exactly these keys:
{
  "refused": boolean,
  "refusal_reason": string,
  "documented": [{"claim": string, "quote": string, "source_id": string}],
  "interpretation": string,
  "uncertainty": string,
  "followups": [string]
}

"source_id" must be one of the bracketed ids in the evidence, e.g. "S3".
"followups" holds at most three short questions the corpus can actually answer."""

CONTEMPORARY_PATTERN = re.compile(
    r"\b(today|nowadays|currently|current|recent|recently|modern|present[- ]day|"
    r"this year|last year|these days|202[0-9]|203[0-9])\b",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"\b(19\d{2}|20\d{2})\b")
DEATH_YEAR = 2015


# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------
_QUOTE_MAP = str.maketrans(
    {
        "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00a0": " ",
    }
)


def normalise(text: str) -> str:
    text = text.translate(_QUOTE_MAP)
    text = re.sub(r"[*_`#>]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def quote_is_verbatim(quote: str, chunk_text: str) -> bool:
    """True when the quote appears in the chunk, allowing ellipsis-joined parts."""
    clean_quote = quote.strip()
    if len(clean_quote) < MIN_QUOTE_CHARS:
        return False
    haystack = normalise(chunk_text)
    if normalise(clean_quote) in haystack:
        return True
    # Tolerate a model that joins two fragments with an ellipsis: every
    # fragment must still be present verbatim.
    fragments = [
        f.strip()
        for f in re.split(r"\s*(?:\.\.\.|\u2026)\s*", clean_quote)
        if len(f.strip()) >= 25
    ]
    if len(fragments) >= 2:
        return all(normalise(f) in haystack for f in fragments)
    return False


@dataclass
class TemporalContext:
    contemporary: bool
    note: str = ""
    years: list[int] = field(default_factory=list)


def analyse_time(question: str, results: list[Retrieved]) -> TemporalContext:
    years = [int(y) for y in YEAR_PATTERN.findall(question)]
    latest_source = max((int(r.metadata.get("year", 0)) for r in results), default=0)
    after_death = any(y > DEATH_YEAR for y in years)
    contemporary = bool(CONTEMPORARY_PATTERN.search(question)) or after_death

    if not contemporary:
        return TemporalContext(contemporary=False, years=years)

    if after_death:
        note = (
            "This question refers to events after Lee Kuan Yew's death in March 2015. "
            "The corpus cannot contain a direct statement about them; the answer below "
            "can only show the principles he articulated earlier and is flagged as "
            "interpretation, not as his view on the event itself."
        )
    else:
        span = f" The most recent evidence in this answer is from {latest_source}." if latest_source else ""
        note = (
            "This question is about the present day, while the corpus ends in "
            f"{latest_source or 'the 2010s'}.{span} Applying his earlier reasoning to "
            "current events is interpretation, not a documented statement."
        )
    return TemporalContext(contemporary=True, note=note, years=years)


# --------------------------------------------------------------------------
# Prompt construction
# --------------------------------------------------------------------------
def build_evidence(results: list[Retrieved], max_chars: int) -> tuple[str, dict[str, Retrieved]]:
    blocks: list[str] = []
    mapping: dict[str, Retrieved] = {}
    used = 0
    for index, result in enumerate(results, start=1):
        source_id = f"S{index}"
        meta = result.metadata
        header = (
            f"[{source_id}] {meta.get('title')} | {meta.get('date')} | "
            f"{meta.get('venue')} | {meta.get('source_type')}"
        )
        body = result.text.strip()
        if used + len(body) > max_chars and blocks:
            break
        blocks.append(f"{header}\n{body}")
        mapping[source_id] = result
        used += len(body)
    return "\n\n---\n\n".join(blocks), mapping


def build_user_prompt(
    question: str,
    evidence: str,
    history: list[ChatTurn],
    temporal: TemporalContext,
) -> str:
    parts: list[str] = []
    if history:
        convo = "\n".join(f"{t.role}: {t.content}" for t in history[-4:])
        parts.append(f"Recent conversation (for pronoun resolution only):\n{convo}")
    if temporal.contemporary:
        parts.append(
            "Note: the user is asking about the present day, but every passage below "
            "predates it. Answer with what he actually argued and put any extension to "
            f"the present in 'interpretation'. {temporal.note}"
        )
    parts.append(f"Question: {question}")
    parts.append(f"Evidence passages:\n\n{evidence}")
    parts.append(
        "Respond with the JSON object only. Quote exactly from the passages above."
    )
    return "\n\n".join(parts)


def parse_json_object(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"```\s*$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"model returned malformed JSON: {exc}; body started {text[start:start + 160]!r}"
            ) from exc
    raise ValueError(f"model returned no JSON object; body started {text[:160]!r}")


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------
@dataclass
class VerificationStats:
    proposed: int = 0
    verified: int = 0
    rejected: int = 0
    unknown_source: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "proposed": self.proposed,
            "verified": self.verified,
            "rejected": self.rejected,
            "unknown_source": self.unknown_source,
        }


def verify_claims(
    proposed: list[dict],
    mapping: dict[str, Retrieved],
) -> tuple[list[DocumentedClaim], VerificationStats]:
    stats = VerificationStats()
    verified: list[DocumentedClaim] = []
    seen_quotes: set[str] = set()

    for entry in proposed:
        if not isinstance(entry, dict):
            continue
        quote = str(entry.get("quote", "")).strip()
        claim = str(entry.get("claim", "")).strip()
        source_id = str(entry.get("source_id", "")).strip()
        stats.proposed += 1

        result = mapping.get(source_id)
        if result is None:
            stats.unknown_source += 1
            stats.rejected += 1
            continue
        if not quote or not quote_is_verbatim(quote, result.text):
            stats.rejected += 1
            continue

        fingerprint = normalise(quote)[:160]
        if fingerprint in seen_quotes:
            stats.rejected += 1
            continue
        seen_quotes.add(fingerprint)

        verified.append(
            DocumentedClaim(
                claim=claim or quote,
                quote=quote,
                source_ids=[source_id],
                verified=True,
            )
        )
        stats.verified += 1

    return verified, stats


# --------------------------------------------------------------------------
# Extractive fallback
# --------------------------------------------------------------------------
def _split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", text) if s.strip()]


def extractive_answer(
    question: str,
    results: list[Retrieved],
    mapping: dict[str, Retrieved],
) -> tuple[list[DocumentedClaim], dict[str, int], float]:
    """Quote the best-matching retrieved sentences verbatim, with no synthesis.

    ``claim`` is left empty on purpose: without a model there is nothing to
    summarise, so the UI shows the quotation alone rather than a fake gloss.

    Returns the claims, verification stats, and the best term coverage found.
    Coverage is reported so the caller can tell a real answer from a passage
    that merely shares a few words with the question.
    """
    from .retrieval import tokenise

    empty_stats = {"proposed": 0, "verified": 0, "rejected": 0, "unknown_source": 0}
    terms = tokenise(question)
    if not terms:
        return [], empty_stats, 0.0

    scored: list[tuple[float, str, str]] = []
    best_coverage = 0.0
    for source_id, result in mapping.items():
        for sentence in _split_sentences(result.text):
            if len(sentence) < MIN_EXTRACTIVE_SENTENCE:
                continue
            shared = terms & tokenise(sentence)
            coverage = len(shared) / len(terms)
            best_coverage = max(best_coverage, coverage)
            if len(shared) < MIN_EXTRACTIVE_TERMS:
                continue
            # Rank by how much of the question the sentence actually covers,
            # with a mild penalty so a very long sentence does not win by volume.
            score = coverage / (1 + len(sentence) / 600)
            scored.append((score, sentence, source_id))

    scored.sort(key=lambda item: item[0], reverse=True)
    claims: list[DocumentedClaim] = []
    seen_quotes: set[str] = set()
    per_source: dict[str, int] = {}
    for _, sentence, source_id in scored:
        if len(claims) >= 4:
            break
        fingerprint = normalise(sentence)[:160]
        if fingerprint in seen_quotes:
            continue
        # At most two quotes per passage keeps the answer readable.
        if per_source.get(source_id, 0) >= 2:
            continue
        seen_quotes.add(fingerprint)
        per_source[source_id] = per_source.get(source_id, 0) + 1
        claims.append(
            DocumentedClaim(
                claim="",
                quote=sentence,
                source_ids=[source_id],
                verified=True,
            )
        )
    stats = {"proposed": len(claims), "verified": len(claims), "rejected": 0, "unknown_source": 0}
    return claims, stats, best_coverage


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
class AnswerEngine:
    def __init__(
        self,
        settings: Settings,
        retriever: Retriever,
        llm: LLMClient,
    ) -> None:
        self.settings = settings
        self.retriever = retriever
        self.llm = llm

    def answer(
        self,
        question: str,
        history: list[ChatTurn] | None = None,
        top_k: int | None = None,
        model: str | None = None,
    ) -> AnswerResponse:
        started = time.perf_counter()
        history = history or []

        results = self.retriever.retrieve(question, top_k=top_k)
        if not results:
            return self._refusal(
                question,
                "The knowledge base is empty. Run the ingestion step first: "
                "`python -m app.cli ingest`.",
                started,
            )

        if not self.retriever.is_supported(results):
            best = self.retriever.best_similarity(results)
            return self._refusal(
                question,
                "The retrieved passages are not close enough to this question to "
                f"support an evidence-based answer (best similarity {best:.2f}, "
                f"minimum {self.settings.min_relevance:.2f}).",
                started,
                results=results,
            )

        temporal = analyse_time(question, results)
        evidence, mapping = build_evidence(results, self.settings.max_context_chars)
        mode = "llm" if self.llm.enabled else "extractive"

        documented: list[DocumentedClaim] = []
        interpretation = ""
        uncertainty = ""
        refusal_reason: str | None = None
        followups: list[str] = []
        stats: dict[str, int] = {}
        refused = False
        confidence: Literal["supported", "weak"] = "supported"
        coverage = 1.0
        answered_model: str | None = None

        if self.llm.enabled:
            try:
                raw = self.llm.complete(
                    SYSTEM_PROMPT,
                    build_user_prompt(question, evidence, history, temporal),
                    model=model,
                )
                answered_model = raw.model
                payload = parse_json_object(raw.text)
                proposed = payload.get("documented") or []
                if not isinstance(proposed, list):
                    proposed = []
                documented, verification = verify_claims(proposed, mapping)
                stats = verification.as_dict()
                interpretation = str(payload.get("interpretation") or "").strip()
                uncertainty = str(payload.get("uncertainty") or "").strip()
                followups = [str(f).strip() for f in (payload.get("followups") or []) if str(f).strip()][:3]

                model_refused = bool(payload.get("refused"))
                if model_refused and not documented:
                    refused = True
                    refusal_reason = str(payload.get("refusal_reason") or "").strip() or (
                        "The retrieved sources do not answer this question."
                    )
                elif not documented:
                    # The model answered without a single verifiable quote.
                    refused = True
                    refusal_reason = (
                        "The answer could not be tied to a verbatim quotation from the "
                        "sources, so it was withheld rather than shown unverified."
                    )
            except (LLMError, ValueError) as exc:
                documented, stats, coverage = extractive_answer(question, results, mapping)
                mode = "extractive"
                interpretation = ""
                uncertainty = (
                    "The language model was unavailable, so this answer is limited to "
                    "verbatim quotations from the sources. "
                    f"({type(exc).__name__}: {str(exc)[:300]})"
                )
                followups = []
        else:
            documented, stats, coverage = extractive_answer(question, results, mapping)
            uncertainty = (
                "No language model is configured, so this response quotes the sources "
                "verbatim instead of synthesising an answer. Set LKY_LLM_PROVIDER and "
                "LKY_LLM_API_KEY to enable synthesis."
            )
            if not documented:
                refused = True
                refusal_reason = (
                    "Relevant passages were found, but no sentence in them directly "
                    "addresses this question."
                )
            elif coverage < MIN_EXTRACTIVE_COVERAGE:
                # Without a model we cannot verify that a passage answers the
                # question rather than merely sharing vocabulary with it. Show
                # the quotations, but mark them as unconfirmed rather than
                # presenting them as an answer.
                confidence = "weak"
                uncertainty = (
                    "These passages are topically related to your question, but no "
                    "sentence closely matches what you asked. Treat them as leads, not "
                    "as an answer. Configure a language model for a synthesised, "
                    "checked response."
                )

        cited_ids = {sid for claim in documented for sid in claim.source_ids}
        sources = self._sources(results, mapping, cited_ids)

        if refused:
            documented = []
            interpretation = ""
            # A refusal cannot carry a confidence verdict about an answer.
            confidence = "weak"

        return AnswerResponse(
            question=question,
            mode=mode,
            refused=refused,
            refusal_reason=refusal_reason,
            confidence=confidence,
            documented=documented,
            interpretation=interpretation,
            uncertainty=uncertainty,
            contemporary_note=temporal.note,
            sources=sources,
            followups=followups,
            verification=stats,
            latency_ms=int((time.perf_counter() - started) * 1000),
            model=answered_model,
        )

    def _sources(
        self,
        results: list[Retrieved],
        mapping: dict[str, Retrieved],
        cited_ids: set[str],
    ) -> list[SourceOut]:
        out: list[SourceOut] = []
        for source_id, result in mapping.items():
            meta = result.metadata
            out.append(
                SourceOut(
                    id=source_id,
                    doc_id=str(meta.get("doc_id", "")),
                    title=str(meta.get("title", "")),
                    date=str(meta.get("date", "")),
                    venue=str(meta.get("venue", "")),
                    publisher=str(meta.get("publisher", "")),
                    source_type=str(meta.get("source_type", "")),
                    url=str(meta.get("url", "")),
                    license_note=str(meta.get("license_note", "")),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    excerpt=result.text.strip(),
                    similarity=round(result.similarity, 4),
                    cited=source_id in cited_ids,
                )
            )
        return out

    def _refusal(
        self,
        question: str,
        reason: str,
        started: float,
        results: list[Retrieved] | None = None,
    ) -> AnswerResponse:
        sources: list[SourceOut] = []
        if results:
            _, mapping = build_evidence(results, self.settings.max_context_chars)
            sources = self._sources(results, mapping, set())
        return AnswerResponse(
            question=question,
            mode="llm" if self.llm.enabled else "extractive",
            refused=True,
            refusal_reason=reason,
            sources=sources,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
