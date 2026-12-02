"""Tests for quote verification, JSON parsing, temporal analysis, extractive mode."""

import pytest

from app.generation import (
    MIN_QUOTE_CHARS,
    analyse_time,
    extractive_answer,
    parse_json_object,
    quote_is_verbatim,
    verify_claims,
)

CHUNK = (
    "The president also has the veto on appointments to important positions like "
    "the Chief Justice, Chief of Defence Force, Commissioner of Police, the "
    "Attorney General, Auditor General and other key positions that uphold the "
    "integrity of the institutions of government."
)


# -- quote_is_verbatim ------------------------------------------------------
def test_accepts_exact_quote():
    assert quote_is_verbatim(CHUNK, CHUNK)


def test_accepts_typographic_variants():
    chunk = "It\u2019s a \u201cserious\u201d matter for the government to consider carefully."
    quote = 'It\'s a "serious" matter for the government to consider carefully.'
    assert quote_is_verbatim(quote, chunk)


def test_accepts_whitespace_variants():
    quote = "The president also has the veto on appointments   to important\npositions"
    assert quote_is_verbatim(quote, CHUNK)


def test_rejects_paraphrase():
    quote = "The president can block senior appointments to protect institutional integrity."
    assert not quote_is_verbatim(quote, CHUNK)


def test_rejects_short_quote():
    quote = CHUNK[: MIN_QUOTE_CHARS - 1]
    assert not quote_is_verbatim(quote, CHUNK)


def test_ellipsis_accepted_only_when_all_fragments_present():
    first = "The president also has the veto on appointments to important positions"
    last = "other key positions that uphold the integrity of the institutions of government"
    assert quote_is_verbatim(f"{first} ... {last}", CHUNK)
    assert not quote_is_verbatim(f"{first} ... something never said anywhere", CHUNK)


# -- verify_claims ---------------------------------------------------------
def _mapping(make_hit):
    return {"S1": make_hit(CHUNK)}


def test_verify_keeps_valid_claim(make_hit):
    claims, stats = verify_claims(
        [{"claim": "He described the veto.", "quote": CHUNK, "source_id": "S1"}],
        _mapping(make_hit),
    )
    assert len(claims) == 1
    assert claims[0].verified
    assert stats.verified == 1 and stats.rejected == 0


def test_verify_drops_unknown_source(make_hit):
    claims, stats = verify_claims(
        [{"claim": "x", "quote": CHUNK, "source_id": "S9"}],
        _mapping(make_hit),
    )
    assert claims == []
    assert stats.unknown_source == 1
    assert stats.rejected == 1


def test_verify_drops_non_verbatim_quote(make_hit):
    claims, stats = verify_claims(
        [{"claim": "x", "quote": "He loved the veto power deeply.", "source_id": "S1"}],
        _mapping(make_hit),
    )
    assert claims == []
    assert stats.rejected == 1
    assert stats.unknown_source == 0


def test_verify_dedupes_repeated_quotes(make_hit):
    entry = {"claim": "x", "quote": CHUNK, "source_id": "S1"}
    claims, stats = verify_claims([entry, dict(entry)], _mapping(make_hit))
    assert len(claims) == 1
    assert stats.proposed == 2 and stats.verified == 1 and stats.rejected == 1


def test_verify_ignores_non_dict_entries(make_hit):
    claims, stats = verify_claims(["nope", None], _mapping(make_hit))
    assert claims == []
    assert stats.proposed == 0


# -- parse_json_object -----------------------------------------------------
def test_parse_plain_json():
    assert parse_json_object('{"a": 1}') == {"a": 1}


def test_parse_fenced_json():
    assert parse_json_object('```json\n{"a": 2}\n```') == {"a": 2}


def test_parse_json_embedded_in_prose():
    assert parse_json_object('Sure, here it is: {"a": 3} hope that helps') == {"a": 3}


def test_parse_rejects_garbage():
    with pytest.raises(ValueError):
        parse_json_object("I cannot answer that.")


# -- analyse_time ----------------------------------------------------------
def test_contemporary_question_is_flagged(make_hit):
    ctx = analyse_time("What would he say about governance today?", [make_hit(CHUNK)])
    assert ctx.contemporary
    assert ctx.note


def test_post_2015_question_mentions_death(make_hit):
    ctx = analyse_time("What did he say about the 2018 summit?", [make_hit(CHUNK)])
    assert ctx.contemporary
    assert "March 2015" in ctx.note


def test_historical_question_is_not_contemporary(make_hit):
    ctx = analyse_time("What did he say about the 1965 separation?", [make_hit(CHUNK)])
    assert not ctx.contemporary
    assert ctx.note == ""


# -- extractive_answer -----------------------------------------------------
def test_extractive_quotes_are_verbatim(make_hit):
    text = (
        "Corruption has to be eradicated at all levels of government and the "
        "leadership must set the standard for everyone else to follow."
    )
    claims, stats, _ = extractive_answer(
        "What did he say about corruption in government?",
        [make_hit(text)],
        {"S1": make_hit(text)},
    )
    assert claims
    for claim in claims:
        assert claim.quote in text
        assert claim.claim == ""


def test_extractive_dedupes_identical_sentences(make_hit):
    sentence = (
        "A clean and efficient government was the competitive advantage that "
        "Singapore offered to investors who valued predictability."
    )
    hit = make_hit(sentence)
    claims, _, _ = extractive_answer(
        "What advantage did clean government give Singapore to investors?",
        [hit],
        {"S1": hit, "S2": make_hit(sentence, doc_id="doc-b")},
    )
    assert len(claims) == 1


def test_extractive_caps_at_four(make_hit):
    sentences = " ".join(
        f"Government integrity matters because reason{i} is essential to public trust."
        for i in range(8)
    )
    hit = make_hit(sentences)
    claims, _, _ = extractive_answer(
        "Why does government integrity matter for public trust?",
        [hit],
        {"S1": hit},
    )
    assert len(claims) <= 4
