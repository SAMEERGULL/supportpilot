"""Document store + retrieval for SupportPilot (Phase 1).

Docs are split into paragraph chunks and indexed with TF-IDF (scikit-learn).
TF-IDF keeps this runnable anywhere with no model download; Phase 1b can swap
in embeddings behind the same `search()` interface.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "docs"

# Below this cosine score we treat a chunk as "not actually relevant".
MIN_SCORE = 0.08


@dataclass
class Chunk:
    chunk_id: str
    doc_name: str   # file name, e.g. 03_refund_policy.md
    title: str      # first markdown heading of the doc
    text: str


def _title_of(markdown: str, fallback: str) -> str:
    for line in markdown.splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()
    return fallback


MIN_CHUNK_CHARS = 80  # fragments shorter than this get merged into the previous chunk
_BULLET = re.compile(r"^\s*[-*]\s+")


def chunk_document(doc_name: str, markdown: str) -> list[Chunk]:
    """Paragraph chunks; bullet lists become one chunk per bullet; tiny fragments merge.

    - Per-bullet chunks make precise citations ("Pro: $12...") possible.
    - Merging short fragments avoids orphan one-liners that match too eagerly
      under TF-IDF length normalization and carry no context on their own.
    """
    title = _title_of(markdown, doc_name)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", markdown) if b.strip()]

    def is_list(block: str) -> bool:
        return any(_BULLET.match(line) for line in block.splitlines())

    blocks = [b for b in blocks if not b.startswith("#")]
    pieces: list[str] = []
    pending_intro = ""
    for idx, block in enumerate(blocks):
        lines = block.splitlines()
        if is_list(block):
            intro_lines, bullets = [], []
            for line in lines:
                if _BULLET.match(line):
                    bullets.append(_BULLET.sub("", line).strip())
                elif bullets:  # wrapped continuation of the previous bullet
                    bullets[-1] += " " + line.strip()
                else:
                    intro_lines.append(line.strip())
            prefix = " ".join([pending_intro, *intro_lines]).strip()
            pieces.extend(f"{prefix} {b}".strip() for b in bullets)
            pending_intro = ""
        else:
            text = " ".join(l.strip() for l in lines)
            nxt = blocks[idx + 1] if idx + 1 < len(blocks) else ""
            if is_list(nxt) and len(text) < 200:
                pending_intro = text  # short lead-in sentence for the list that follows
            else:
                pieces.append(text)

    pieces = [p.replace("**", "") for p in pieces]  # drop markdown bold markers

    merged: list[str] = []
    for piece in pieces:
        if merged and len(piece) < MIN_CHUNK_CHARS:
            merged[-1] += " " + piece
        else:
            merged.append(piece)

    return [Chunk(f"{doc_name}#{i}", doc_name, title, text) for i, text in enumerate(merged)]


_TOKEN = re.compile(r"[a-z0-9$]+")
_STOP = set(ENGLISH_STOP_WORDS)


def _stem(word: str) -> str:
    """Tiny suffix stripper so plan/plans, cancel/canceling, export/exports match."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _analyze(text: str) -> list[str]:
    words = [w for w in _TOKEN.findall(text.lower()) if w not in _STOP]
    return [_stem(w) for w in words]


# Stopgap for vocabulary mismatch ("cost" vs "pricing"). Query-side only.
# The real fix is embedding-based retrieval (planned follow-up); keep this tiny.
_QUERY_EXPANSIONS = {
    "cost": "pricing price month",
    "costs": "pricing price month",
    "price": "pricing month",
    "fee": "pricing price month",
    "reimburse": "refund",
    "reimbursed": "refund",
    "signin": "login sign",
    "log": "login sign",
}


def _expand_query(query: str) -> str:
    extra = [_QUERY_EXPANSIONS[w] for w in _TOKEN.findall(query.lower()) if w in _QUERY_EXPANSIONS]
    return " ".join([query, *extra])


class DocStore:
    def __init__(self) -> None:
        self._docs: dict[str, str] = {}
        self._chunks: list[Chunk] = []
        self._vectorizer: TfidfVectorizer | None = None
        self._matrix = None

    # ---- ingestion -------------------------------------------------
    def load_dir(self, directory: Path = DOCS_DIR) -> None:
        for path in sorted(directory.glob("*.md")) + sorted(directory.glob("*.txt")):
            self._docs[path.name] = path.read_text(encoding="utf-8")
        self._rebuild()

    def add_document(self, name: str, content: str) -> int:
        """Add or replace a document; returns number of chunks created."""
        self._docs[name] = content
        self._rebuild()
        return len(chunk_document(name, content))

    def list_documents(self) -> list[dict]:
        return [
            {"name": n, "title": _title_of(c, n), "chunks": len(chunk_document(n, c))}
            for n, c in sorted(self._docs.items())
        ]

    def _rebuild(self) -> None:
        self._chunks = [c for n, t in self._docs.items() for c in chunk_document(n, t)]
        if not self._chunks:
            self._vectorizer, self._matrix = None, None
            return
        self._vectorizer = TfidfVectorizer(analyzer=_analyze, sublinear_tf=True)
        # Index title + text so a query like "refund policy" matches the doc title too.
        self._matrix = self._vectorizer.fit_transform(
            [f"{c.title}. {c.text}" for c in self._chunks]
        )

    # ---- retrieval -------------------------------------------------
    def search(self, query: str, k: int = 3) -> list[dict]:
        if not self._chunks or self._vectorizer is None:
            return []
        scores = cosine_similarity(
            self._vectorizer.transform([_expand_query(query)]), self._matrix
        )[0]
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [
            {
                "chunk_id": self._chunks[i].chunk_id,
                "doc_name": self._chunks[i].doc_name,
                "title": self._chunks[i].title,
                "text": self._chunks[i].text,
                "score": round(float(scores[i]), 4),
            }
            for i in ranked
            if scores[i] >= MIN_SCORE
        ]


store = DocStore()
