"""L2 pipeline extending L1 with priority, grouping, retrieval, and assistant."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from src.classifier import classify_message
from src.extractor import extract_items
from src.l2.assistant import answer_query
from src.l2.benchmark import run_benchmark
from src.l2.grouping import build_message_groups
from src.l2.priority import compute_priority_decisions
from src.l2.privacy_router import route_message
from src.l2.retrieval import SemanticIndex, build_documents
from src.l2.state import apply_chronological_updates, build_message_contexts
from src.l2.subject import extract_subjects
from src.pipeline import load_messages
from src.sensitive import detect_sensitive, mask_message


def load_queries(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def run_l1_combined(
    l1_path: Path,
    l2_path: Path | None,
    extra_paths: list[Path] | None = None,
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    messages = load_messages(l1_path)
    if l2_path and l2_path.exists():
        messages.extend(load_messages(l2_path))
    for path in extra_paths or []:
        if path.exists():
            messages.extend(load_messages(path))
    messages.sort(key=lambda row: row["timestamp"])

    classifications: list[dict] = []
    tasks_events: list[dict] = []
    sensitive_findings: list[dict] = []
    task_counter = 0
    event_counter = 0

    for row in messages:
        mid = row["message_id"]
        sender = row["sender"]
        text = row["message"]
        classification = classify_message(mid, sender, text)
        classifications.append(asdict(classification))
        extracted, task_counter, event_counter = extract_items(
            mid, sender, text, classification.category, task_counter, event_counter
        )
        for item in extracted:
            payload = asdict(item)
            if not payload.get("unresolved_fields"):
                payload.pop("unresolved_fields", None)
            tasks_events.append(payload)
        finding = detect_sensitive(mid, text)
        if finding:
            sensitive_findings.append(asdict(finding))

    return messages, classifications, tasks_events, sensitive_findings


def run_l2_pipeline(
    l1_path: Path,
    l2_path: Path,
    output_dir: Path,
    demo_messages_path: Path | None = None,
    demo_queries_path: Path | None = None,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    l2_output = output_dir / "l2"
    l2_output.mkdir(parents=True, exist_ok=True)

    demo_messages: list[dict] = []
    if demo_messages_path and demo_messages_path.exists():
        demo_messages = load_messages(demo_messages_path)

    messages, classifications, tasks_events, sensitive_findings = run_l1_combined(
        l1_path, l2_path, extra_paths=[demo_messages_path] if demo_messages_path else None
    )

    class_map = {c["message_id"]: c for c in classifications}
    extracted_by_message: dict[str, list[dict]] = {}
    for item in tasks_events:
        extracted_by_message.setdefault(item["source_message_id"], []).append(item)

    sensitive_ids = {s["message_id"] for s in sensitive_findings}
    contexts = build_message_contexts(messages, class_map, extracted_by_message, sensitive_ids)

    message_subjects = {ctx.message_id: ctx.subjects or extract_subjects(ctx.text) for ctx in contexts}
    message_order = [m["message_id"] for m in messages]

    items = apply_chronological_updates(contexts, tasks_events)
    priorities = compute_priority_decisions(contexts, items)
    groups = build_message_groups(message_subjects, message_order, items, priorities)

    privacy_decisions = [route_message(m["message_id"], m["message"]) for m in messages]
    privacy_map = {p.message_id: p.route for p in privacy_decisions}

    group_dicts = [asdict(g) for g in groups]
    priority_dicts = [asdict(p) for p in priorities]

    documents = build_documents(messages, group_dicts, tasks_events, priority_dicts)
    index = SemanticIndex()
    index.build(documents)

    queries = load_queries(demo_queries_path) if demo_queries_path and demo_queries_path.exists() else []
    query_texts = [q["query"] for q in queries] or [
        "Which critical tasks are still pending?",
        "What meetings were rescheduled?",
    ]

    assistant_answers = [
        asdict(
            answer_query(
                q["query"],
                index,
                messages,
                groups,
                items,
                priorities,
                privacy_map,
            )
        )
        for q in queries
    ] if queries else []

    benchmark = run_benchmark(
        query_texts,
        messages,
        group_dicts,
        tasks_events,
        priority_dicts,
        groups,
        items,
        priorities,
        privacy_map,
    )

    # Write L1 refreshed outputs (includes L2 messages)
    with (output_dir / "classifications.json").open("w", encoding="utf-8") as handle:
        json.dump(classifications, handle, indent=2, ensure_ascii=False)
    with (output_dir / "tasks_events.json").open("w", encoding="utf-8") as handle:
        json.dump(tasks_events, handle, indent=2, ensure_ascii=False)
    with (output_dir / "sensitive_detections.json").open("w", encoding="utf-8") as handle:
        json.dump(sensitive_findings, handle, indent=2, ensure_ascii=False)

    def _msg_num(mid: str) -> int | None:
        if not mid.startswith("MSG_"):
            return None
        try:
            return int(mid.split("_")[1])
        except (IndexError, ValueError):
            return None

    classification_counts: dict[str, int] = {}
    for entry in classifications:
        cat = entry["category"]
        classification_counts[cat] = classification_counts.get(cat, 0) + 1

    summary = {
        "total_messages": len(messages),
        "l1_messages": sum(1 for m in messages if (n := _msg_num(m["message_id"])) is not None and n <= 900),
        "l2_messages": sum(1 for m in messages if (n := _msg_num(m["message_id"])) is not None and n > 900),
        "demo_messages": sum(1 for m in messages if m["message_id"].startswith("DEMO_")),
        "tasks_extracted": sum(1 for t in tasks_events if t["type"] == "task"),
        "events_extracted": sum(1 for t in tasks_events if t["type"] == "event"),
        "priorities_computed": len(priorities),
        "groups_formed": len(groups),
        "sensitive_detected": len(sensitive_findings),
        "classification_counts": classification_counts,
    }

    paths = {
        "priorities": l2_output / "priorities.json",
        "groups": l2_output / "groups.json",
        "privacy_routing": l2_output / "privacy_routing.json",
        "benchmark_report": l2_output / "benchmark_report.json",
        "assistant_answers": l2_output / "assistant_answers.json",
        "summary": l2_output / "summary.json",
    }

    with paths["priorities"].open("w", encoding="utf-8") as handle:
        json.dump(priority_dicts, handle, indent=2, ensure_ascii=False)
    with paths["groups"].open("w", encoding="utf-8") as handle:
        json.dump(group_dicts, handle, indent=2, ensure_ascii=False)
    with paths["privacy_routing"].open("w", encoding="utf-8") as handle:
        json.dump([asdict(p) for p in privacy_decisions], handle, indent=2, ensure_ascii=False)
    with paths["benchmark_report"].open("w", encoding="utf-8") as handle:
        json.dump(benchmark, handle, indent=2, ensure_ascii=False)
    with paths["assistant_answers"].open("w", encoding="utf-8") as handle:
        json.dump(assistant_answers, handle, indent=2, ensure_ascii=False)
    with paths["summary"].open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    with (output_dir / "summary.json").open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    return {"summary": summary, "paths": {k: str(v) for k, v in paths.items()}, "benchmark": benchmark}
