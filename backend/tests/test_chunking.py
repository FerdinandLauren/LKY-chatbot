"""Tests for the chunker: bounds, ids, overlap, and document isolation."""

from app.chunking import chunk_corpus, chunk_document


def _paragraph(word: str, count: int) -> str:
    return " ".join(f"{word}{i}" for i in range(count)) + "."


def test_chunk_ids_are_monotonic_and_prefixed(make_doc):
    doc = make_doc("\n\n".join(_paragraph("alpha", 60) for _ in range(6)))
    chunks = chunk_document(doc, chunk_size=300, chunk_overlap=50)
    assert len(chunks) > 1
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.id == f"doc-a:{i:03d}" for i, c in enumerate(chunks))


def test_chunk_size_bound_respected(make_doc):
    doc = make_doc("\n\n".join(_paragraph("word", 80) for _ in range(8)))
    size, overlap = 400, 80
    chunks = chunk_document(doc, chunk_size=size, chunk_overlap=overlap)
    # The overlap tail is carried on top of the budget and joined with "\n\n".
    assert all(len(c.text) <= size + overlap + 2 for c in chunks)


def test_consecutive_chunks_share_overlap(make_doc):
    doc = make_doc("\n\n".join(_paragraph("term", 70) for _ in range(6)))
    chunks = chunk_document(doc, chunk_size=400, chunk_overlap=80)
    assert len(chunks) >= 2
    tail = chunks[0].text[-40:]
    assert tail in chunks[1].text


def test_chunks_never_cross_documents(make_doc):
    first = make_doc(_paragraph("first", 120), doc_id="doc-a")
    second = make_doc(_paragraph("second", 120), doc_id="doc-b")
    chunks = chunk_corpus([first, second], chunk_size=300, chunk_overlap=50)
    for chunk in chunks:
        if chunk.doc_id == "doc-a":
            assert "second0" not in chunk.text
        else:
            assert "first0" not in chunk.text
    assert {c.doc_id for c in chunks} == {"doc-a", "doc-b"}


def test_oversized_paragraph_is_hard_split(make_doc):
    long_paragraph = _paragraph("token", 400)
    doc = make_doc(long_paragraph)
    chunks = chunk_document(doc, chunk_size=300, chunk_overlap=0)
    assert len(chunks) > 3
    assert all(len(c.text) <= 302 for c in chunks)


def test_hard_split_loses_no_words(make_doc):
    paragraph = _paragraph("keep", 300)
    doc = make_doc(paragraph)
    chunks = chunk_document(doc, chunk_size=250, chunk_overlap=0)
    joined = " ".join(c.text for c in chunks)
    for index in range(300):
        assert f"keep{index}" in joined


def test_empty_document_yields_no_chunks(make_doc):
    assert chunk_document(make_doc("   \n\n  ")) == []


def test_metadata_carries_provenance(make_doc):
    doc = make_doc(_paragraph("alpha", 40))
    chunk = chunk_document(doc, chunk_size=900, chunk_overlap=150)[0]
    meta = chunk.metadata()
    assert meta["doc_id"] == "doc-a"
    assert meta["date"] == "2005-04-28"
    assert meta["year"] == 2005
    assert meta["source_type"] == "speech"
    assert meta["url"] == "https://example.org/record"
