"""Tests for text extraction and cleaning."""

from app.corpus import clean_text, decode_bytes, html_to_text


def test_clean_text_normalises_typography():
    raw = "\u2018quoted\u2019 and \u201cdouble\u201d \u2013 dash \u2014 long \u2026 end"
    out = clean_text(raw)
    assert "'quoted'" in out
    assert '"double"' in out
    assert "- dash - long ... end" in out


def test_clean_text_strips_nbsp_and_control_chars():
    out = clean_text("alpha\u00a0beta\x07gamma")
    assert "alpha beta" in out
    assert "\x07" not in out


def test_clean_text_collapses_blank_lines():
    out = clean_text("one\n\n\n\n\ntwo")
    assert out == "one\n\ntwo"


def test_clean_text_drops_archive_boilerplate():
    raw = (
        "Singapore Government Press Release\n"
        "Media Division, Ministry of Information and The Arts\n"
        "Please check against delivery\n"
        "The actual speech begins here."
    )
    out = clean_text(raw)
    assert "The actual speech begins here." in out
    assert "Singapore Government Press Release" not in out
    assert "Please check against delivery" not in out


def test_clean_text_keeps_real_sentences():
    sentence = "Corruption eats into any system, regardless of ideology."
    assert sentence in clean_text(sentence)


def test_html_to_text_extracts_body_and_skips_script():
    html = (
        b"<html><head><title>T</title><style>.x{}</style></head>"
        b"<body><script>alert(1)</script><p>Real content &amp; more</p></body></html>"
    )
    out = html_to_text(html)
    assert "Real content & more" in out
    assert "alert(1)" not in out
    assert ".x{}" not in out


def test_html_to_text_decodes_cp1252():
    html = "<p>café résumé</p>".encode("cp1252")
    out = html_to_text(html)
    assert "café" in out


def test_decode_bytes_prefers_utf8():
    assert decode_bytes("naïve".encode("utf-8")) == "naïve"
