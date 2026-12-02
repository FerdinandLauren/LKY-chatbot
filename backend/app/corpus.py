"""Corpus loading and text extraction.

Raw files live in ``backend/data/raw`` and are described by a curated manifest
(``backend/data/sources.json``). This module turns them into clean plain text
under ``backend/data/corpus`` and exposes the metadata the rest of the pipeline
needs. It never invents content: every character in the corpus comes from the
downloaded primary source.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
    "table", "blockquote", "section", "article", "ul", "ol", "pre",
}
SKIP_TAGS = {"script", "style", "head", "o:p", "xml", "title"}

# Lines that are archive boilerplate rather than Lee Kuan Yew's words.
BOILERPLATE = (
    "singapore government press release",
    "singapore government press",
    "media division, ministry of information",
    "media relations division",
    "ministry of information, communications and the arts,",
    "ministry of culture",
    "mita building",
    "36th storey, psa building",
    "tel:",
    "please check against delivery",
    "embargoed till after delivery",
    "embarged till after delivery",
    "national archives of singapore",
    "an institution of national library board",
    "report vulnerability",
    "privacy statement",
    "terms of use",
    "last updated",
)

# A document's real text starts at a title or at a long prose line; everything
# before it is press-release front matter.
_TITLE_MARKERS = ("speech by", "address by", "transcript of", "keynote", "statement by")


def _looks_like_body_start(line: str) -> bool:
    lowered = line.lower()
    if any(lowered.startswith(marker) for marker in _TITLE_MARKERS):
        return True
    # Long prose lines are never part of a masthead.
    return len(line) > 110 and len(line.split()) > 12


class _TextExtractor(HTMLParser):
    """Minimal HTML -> text converter tuned for legacy Word-generated pages."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self._skip_depth += 1
        elif tag in BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag in BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def decode_bytes(raw: bytes) -> str:
    """Decode archive HTML/PDF text, which is frequently windows-1252."""
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def html_to_text(raw: bytes) -> str:
    parser = _TextExtractor()
    parser.feed(decode_bytes(raw))
    parser.close()
    return parser.text()


def pdf_to_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise RuntimeError("pypdf is required to read PDF sources") from exc

    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(pages)


def clean_text(text: str) -> str:
    """Normalise whitespace, repair mojibake, and drop archive boilerplate."""
    text = text.replace("\u00a0", " ").replace("\ufeff", "")
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", " - ")
    text = text.replace("\u2026", "...")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)

    lines: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not line:
            lines.append("")
            continue
        lowered = line.lower()
        if any(lowered.startswith(marker) for marker in BOILERPLATE):
            continue
        if re.fullmatch(r"[_\-=*~\s]{3,}", line):  # separators
            continue
        if re.fullmatch(r"\d{1,3}", line):  # stray page numbers
            continue
        if len(line) <= 2 and not line.isalnum():
            continue
        lines.append(line)

    # Drop the press-release masthead: everything before the speech title or the
    # first long prose line. Headers in these records wrap across lines, so a
    # per-line prefix test cannot catch them.
    for index, line in enumerate(lines[:60]):
        if line and _looks_like_body_start(line):
            lines = lines[index:]
            break

    # Collapse runs of blank lines.
    joined = "\n".join(lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


@dataclass
class SourceDoc:
    doc_id: str
    title: str
    date: str  # ISO 8601 (YYYY-MM-DD)
    venue: str
    publisher: str
    source_type: str
    url: str
    license_note: str
    raw_file: str
    topic: list[str] = field(default_factory=list)
    text: str = ""

    @property
    def year(self) -> int:
        return int(self.date[:4])


def load_manifest(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["documents"]


def build_corpus(
    manifest_path: Path,
    raw_dir: Path,
    out_dir: Path,
) -> list[SourceDoc]:
    """Extract every manifest entry into ``out_dir`` as ``<doc_id>.txt``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    docs: list[SourceDoc] = []

    for entry in load_manifest(manifest_path):
        raw_path = raw_dir / entry["raw_file"]
        if not raw_path.exists():
            raise FileNotFoundError(f"missing raw source: {raw_path}")

        if raw_path.suffix.lower() == ".pdf":
            text = pdf_to_text(raw_path)
        else:
            text = html_to_text(raw_path.read_bytes())

        text = clean_text(text)
        if len(text.split()) < 150:
            raise ValueError(
                f"{entry['doc_id']}: extracted only {len(text.split())} words; "
                "refusing to index a near-empty document"
            )

        doc = SourceDoc(
            doc_id=entry["doc_id"],
            title=entry["title"],
            date=entry["date"],
            venue=entry["venue"],
            publisher=entry["publisher"],
            source_type=entry["source_type"],
            url=entry["url"],
            license_note=entry["license_note"],
            raw_file=entry["raw_file"],
            topic=entry.get("topic", []),
            text=text,
        )
        (out_dir / f"{doc.doc_id}.txt").write_text(text, encoding="utf-8")
        docs.append(doc)

    index = [
        {
            "doc_id": d.doc_id,
            "title": d.title,
            "date": d.date,
            "venue": d.venue,
            "publisher": d.publisher,
            "source_type": d.source_type,
            "url": d.url,
            "license_note": d.license_note,
            "topic": d.topic,
            "words": len(d.text.split()),
        }
        for d in docs
    ]
    (out_dir / "index.json").write_text(
        json.dumps({"documents": index}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return docs


def load_corpus(corpus_dir: Path) -> list[SourceDoc]:
    """Read a previously built corpus directory."""
    index_path = corpus_dir / "index.json"
    if not index_path.exists():
        return []
    entries = json.loads(index_path.read_text(encoding="utf-8"))["documents"]
    docs: list[SourceDoc] = []
    for entry in entries:
        text_path = corpus_dir / f"{entry['doc_id']}.txt"
        docs.append(
            SourceDoc(
                doc_id=entry["doc_id"],
                title=entry["title"],
                date=entry["date"],
                venue=entry["venue"],
                publisher=entry["publisher"],
                source_type=entry["source_type"],
                url=entry["url"],
                license_note=entry["license_note"],
                raw_file="",
                topic=entry.get("topic", []),
                text=text_path.read_text(encoding="utf-8"),
            )
        )
    return docs
