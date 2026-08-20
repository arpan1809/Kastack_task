"""TF-IDF semantic retrieval over masked messages and structured metadata."""

from __future__ import annotations

from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.sensitive import mask_message


@dataclass
class RetrievalHit:
    doc_id: str
    doc_type: str
    text: str
    score: float


class SemanticIndex:
    def __init__(self) -> None:
        self._vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
        self._matrix = None
        self._docs: list[dict] = []

    @property
    def size_bytes(self) -> int:
        if self._matrix is None:
            return 0
        return int(self._matrix.data.nbytes + self._matrix.indices.nbytes + self._matrix.indptr.nbytes)

    def build(self, documents: list[dict]) -> None:
        self._docs = documents
        corpus = [doc["text"] for doc in documents]
        self._matrix = self._vectorizer.fit_transform(corpus)

    def search(self, query: str, top_k: int = 8) -> list[RetrievalHit]:
        if self._matrix is None or not self._docs:
            return []
        query_vec = self._vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self._matrix).flatten()
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        hits: list[RetrievalHit] = []
        for idx in ranked[:top_k]:
            if scores[idx] <= 0.05:
                continue
            doc = self._docs[idx]
            hits.append(
                RetrievalHit(
                    doc_id=doc["id"],
                    doc_type=doc["type"],
                    text=doc["text"],
                    score=round(float(scores[idx]), 4),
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
    terms = [t.lower() for t in query.split() if len(t) > 2]
    hits: list[RetrievalHit] = []
    for doc in documents:
        text = doc["text"].lower()
        score = sum(1 for term in terms if term in text) / max(len(terms), 1)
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
