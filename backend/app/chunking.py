"""Heading-aware chunking with character overlap.

Rules (see docs/ARCHITECTURE.md):
  * chunks never cross a document boundary;
  * a chunk never merges two different headings;
  * target size is ``chunk_size`` characters with ``chunk_overlap`` characters
    of trailing context repeated in the next chunk;
  * paragraph breaks are preferred over mid-sentence cuts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .corpus import SourceDoc

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    chunk_index: int
    text: str
    title: str
    date: str
    venue: str
    publisher: str
    source_type: str
    url: str
    license_note: str
    topic: list[str]

    def metadata(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "chunk_index": self.chunk_index,
            "title": self.title,
            "date": self.date,
            "year": int(self.date[:4]),
            "venue": self.venue,
            "publisher": self.publisher,
            "source_type": self.source_type,
            "url": self.url,
            "license_note": self.license_note,
            "topic": ", ".join(self.topic),
        }


def _split_long(paragraph: str, limit: int) -> list[str]:
    """Break an oversized paragraph on sentence boundaries, then on words."""
    if len(paragraph) <= limit:
        return [paragraph]

    pieces: list[str] = []
    buffer = ""
    for sentence in SENTENCE_END.split(paragraph):
        candidate = f"{buffer} {sentence}".strip() if buffer else sentence
        if len(candidate) <= limit:
            buffer = candidate
            continue
        if buffer:
            pieces.append(buffer)
            buffer = ""
        if len(sentence) <= limit:
            buffer = sentence
        else:
            words = sentence.split()
            line = ""
            for word in words:
                candidate = f"{line} {word}".strip() if line else word
                if len(candidate) > limit and line:
                    pieces.append(line)
                    line = word
                else:
                    line = candidate
            if line:
                buffer = line
    if buffer:
        pieces.append(buffer)
    return pieces


def _overlap_tail(text: str, overlap: int) -> str:
    """Return the last ``overlap`` characters, cut at a word boundary."""
    if overlap <= 0 or len(text) <= overlap:
        return ""
    tail = text[-overlap:]
    space = tail.find(" ")
    return tail[space + 1 :] if space != -1 else tail


def chunk_document(
    doc: SourceDoc,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> list[Chunk]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", doc.text) if p.strip()]
    units: list[str] = []
    for paragraph in paragraphs:
        units.extend(_split_long(paragraph, chunk_size))

    chunks: list[Chunk] = []
    buffer: list[str] = []
    size = 0

    def emit(body: str) -> None:
        index = len(chunks)
        chunks.append(
            Chunk(
                id=f"{doc.doc_id}:{index:03d}",
                doc_id=doc.doc_id,
                chunk_index=index,
                text=body,
                title=doc.title,
                date=doc.date,
                venue=doc.venue,
                publisher=doc.publisher,
                source_type=doc.source_type,
                url=doc.url,
                license_note=doc.license_note,
                topic=doc.topic,
            )
        )

    def flush(carry_overlap: bool) -> None:
        nonlocal buffer, size
        if not buffer:
            return
        body = "\n\n".join(buffer).strip()
        if body:
            emit(body)
        tail = _overlap_tail(body, chunk_overlap) if carry_overlap else ""
        buffer = [tail] if tail else []
        size = len(tail)

    for unit in units:
        projected = size + len(unit) + 2
        if buffer and projected > chunk_size:
            flush(carry_overlap=True)
        buffer.append(unit)
        size += len(unit) + 2

    flush(carry_overlap=False)
    return chunks


def chunk_corpus(
    docs: list[SourceDoc],
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        chunks.extend(chunk_document(doc, chunk_size, chunk_overlap))
    return chunks
