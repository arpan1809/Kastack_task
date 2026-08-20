"""TF-IDF semantic retrieval over masked messages and structured metadata."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from src.sensitive import mask_message

TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


@dataclass
class RetrievalHit:
    doc_id: str
    doc_type: str
    text: str
    score: float


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


class SemanticIndex:
    def __init__(self) -> None:
        self._docs: list[dict] = []
        self._doc_tokens: list[list[str]] = []
        self._idf: dict[str, float] = {}
        self._vectors: list[dict[str, float]] = []

    @property
    def size_bytes(self) -> int:
        return sum(len(t) * 8 for vec in self._vectors for t in vec)

    def _build_idf(self, doc_tokens: list[list[str]]) -> dict[str, float]:
        df: Counter[str] = Counter()
        for tokens in doc_tokens:
            for term in set(tokens):
                df[term] += 1
        n = len(doc_tokens)
        return {term: math.log((1 + n) / (1 + count)) + 1 for term, count in df.items()}

    def _vectorize(self, tokens: list[str]) -> dict[str, float]:
        counts = Counter(tokens)
        total = len(tokens) or 1
        vec: dict[str, float] = {}
        for term, count in counts.items():
            tf = count / total
            vec[term] = tf * self._idf.get(term, 1.0)
        return vec

    @staticmethod
    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if not a or not b:
            return 0.0
        common = set(a) & set(b)
        dot = sum(a[t] * b[t] for t in common)
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    def build(self, documents: list[dict]) -> None:
        self._docs = documents
        self._doc_tokens = [_tokenize(doc["text"]) for doc in documents]
        self._idf = self._build_idf(self._doc_tokens)
        self._vectors = [self._vectorize(tokens) for tokens in self._doc_tokens]

    def search(self, query: str, top_k: int = 8) -> list[RetrievalHit]:
        if not self._docs:
            return []
        query_vec = self._vectorize(_tokenize(query))
        scored = [
            (idx, self._cosine(query_vec, vec))
            for idx, vec in enumerate(self._vectors)
        ]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        hits: list[RetrievalHit] = []
        for idx, score in scored[:top_k]:
            if score <= 0.03:
                continue
            doc = self._docs[idx]
            hits.append(
                RetrievalHit(
                    doc_id=doc["id"],
                    doc_type=doc["type"],
                    text=doc["text"],
                    score=round(float(score), 4),
                )
            )
        return hits


def build_documents(
    messages: list[dict],
    groups: list[dict],
    tasks_events: list[dict],
    priorities: list[dict],
) -> list[dict]:
    docs: list[dict] = []
    for row in messages:
        docs.append(
            {
                "id": row["message_id"],
                "type": "message",
                "text": mask_message(row["message"]),
            }
        )
    for group in groups:
        docs.append(
            {
                "id": group["group_id"],
                "type": "group",
                "text": f"{group['title']} {group['summary']} status {group['status']} "
                f"messages {' '.join(group['related_message_ids'])}",
            }
        )
    for item in tasks_events:
        docs.append(
            {
                "id": item["item_id"],
                "type": "item",
                "text": f"{item['type']} {item['title']} deadline {item.get('deadline')} "
                f"priority {item.get('priority')} source {item.get('source_message_id')}",
            }
        )
    for decision in priorities:
        docs.append(
            {
                "id": f"{decision['message_id']}:{decision['item_id']}",
                "type": "priority",
                "text": f"priority {decision['priority']} reason {decision['reason']} "
                f"signals {' '.join(decision['signals'])}",
            }
        )
    return docs


def keyword_search(documents: list[dict], query: str, top_k: int = 8) -> list[RetrievalHit]:
    terms = _tokenize(query)
    hits: list[RetrievalHit] = []
    for doc in documents:
        text_terms = set(_tokenize(doc["text"]))
        score = sum(1 for term in terms if term in text_terms) / max(len(terms), 1)
        if score > 0:
            hits.append(
                RetrievalHit(
                    doc_id=doc["id"],
                    doc_type=doc["type"],
                    text=doc["text"],
                    score=round(score, 4),
                )
            )
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:top_k]
