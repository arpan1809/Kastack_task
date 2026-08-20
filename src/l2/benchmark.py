"""Benchmark baseline keyword search vs optimized TF-IDF retrieval."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass

from src.l2.assistant import answer_query
from src.l2.grouping import MessageGroup
from src.l2.priority import PriorityDecision
from src.l2.retrieval import SemanticIndex, build_documents, keyword_search
from src.l2.state import TrackedItem


@dataclass
class BenchmarkResult:
    implementation: str
    avg_query_ms: float
    index_size_bytes: int
    quality_score: float
    notes: str


def run_benchmark(
    queries: list[str],
    messages: list[dict],
    groups: list[dict],
    tasks_events: list[dict],
    priorities: list[dict],
    group_objs: list[MessageGroup],
    items: dict[str, TrackedItem],
    priority_objs: list[PriorityDecision],
    privacy_routes: dict[str, str],
) -> dict:
    documents = build_documents(messages, groups, tasks_events, priorities)

    # Baseline: keyword scan
    kw_start = time.perf_counter()
    kw_hits_total = 0
    for query in queries:
        hits = keyword_search(documents, query, top_k=5)
        kw_hits_total += len(hits)
    kw_elapsed_ms = (time.perf_counter() - kw_start) * 1000 / max(len(queries), 1)

    # Optimized: TF-IDF index
    index = SemanticIndex()
    build_start = time.perf_counter()
    index.build(documents)
    build_ms = (time.perf_counter() - build_start) * 1000

    tf_start = time.perf_counter()
    tf_hits_total = 0
    for query in queries:
        hits = index.search(query, top_k=5)
        tf_hits_total += len(hits)
    tf_elapsed_ms = (time.perf_counter() - tf_start) * 1000 / max(len(queries), 1)

    answered = 0
    for query in queries:
        answer = answer_query(
            query, index, messages, group_objs, items, priority_objs, privacy_routes
        )
        if not answer.insufficient_evidence:
            answered += 1

    kw_quality = round(kw_hits_total / max(len(queries), 1) / 5, 3)
    tf_quality = round(answered / max(len(queries), 1), 3)

    baseline = BenchmarkResult(
        implementation="baseline_keyword_scan",
        avg_query_ms=round(kw_elapsed_ms, 2),
        index_size_bytes=len(str(documents)),
        quality_score=kw_quality,
        notes="Linear keyword scan over all documents per query.",
    )
    optimized = BenchmarkResult(
        implementation="optimized_tfidf_index",
        avg_query_ms=round(tf_elapsed_ms, 2),
        index_size_bytes=index.size_bytes,
        quality_score=tf_quality,
        notes=f"TF-IDF matrix built in {round(build_ms, 2)} ms and reused across queries.",
    )

    speedup = round(baseline.avg_query_ms / max(optimized.avg_query_ms, 0.01), 2)

    return {
        "device_note": "Benchmarks measured locally during pipeline execution.",
        "queries_tested": len(queries),
        "baseline": asdict(baseline),
        "optimized": asdict(optimized),
        "comparison": {
            "response_time_speedup_x": speedup,
            "index_size_change_bytes": optimized.index_size_bytes - baseline.index_size_bytes,
            "quality_change": round(optimized.quality_score - baseline.quality_score, 3),
        },
        "optimized_component": "TF-IDF semantic index replaces per-query linear keyword scan.",
    }
