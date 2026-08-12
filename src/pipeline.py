"""End-to-end pipeline: load messages, classify, extract, detect sensitive data."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from src.classifier import classify_message
from src.extractor import extract_items
from src.sensitive import detect_sensitive, mask_message


def load_messages(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    rows.sort(key=lambda row: row["timestamp"])
    return rows


def load_mandatory_ids(csv_path: Path) -> list[str]:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [row["message_id"] for row in reader]


def run_pipeline(
    messages_path: Path,
    output_dir: Path,
    mandatory_ids_path: Path | None = None,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    messages = load_messages(messages_path)

    classifications = []
    tasks_events = []
    sensitive_findings = []

    task_counter = 0
    event_counter = 0

    for row in messages:
        message_id = row["message_id"]
        sender = row["sender"]
        text = row["message"]

        classification = classify_message(message_id, sender, text)
        classifications.append(asdict(classification))

        extracted, task_counter, event_counter = extract_items(
            message_id,
            sender,
            text,
            classification.category,
            task_counter,
            event_counter,
        )
        for item in extracted:
            payload = asdict(item)
            if not payload["unresolved_fields"]:
                payload.pop("unresolved_fields")
            tasks_events.append(payload)

        finding = detect_sensitive(message_id, text)
        if finding:
            sensitive_findings.append(asdict(finding))

    summary = {
        "total_messages": len(messages),
        "classification_counts": {},
        "tasks_extracted": sum(1 for item in tasks_events if item["type"] == "task"),
        "events_extracted": sum(1 for item in tasks_events if item["type"] == "event"),
        "sensitive_detected": len(sensitive_findings),
    }
    for entry in classifications:
        cat = entry["category"]
        summary["classification_counts"][cat] = summary["classification_counts"].get(cat, 0) + 1

    paths = {
        "classifications": output_dir / "classifications.json",
        "tasks_events": output_dir / "tasks_events.json",
        "sensitive_detections": output_dir / "sensitive_detections.json",
        "summary": output_dir / "summary.json",
    }

    with paths["classifications"].open("w", encoding="utf-8") as handle:
        json.dump(classifications, handle, indent=2, ensure_ascii=False)

    with paths["tasks_events"].open("w", encoding="utf-8") as handle:
        json.dump(tasks_events, handle, indent=2, ensure_ascii=False)

    with paths["sensitive_detections"].open("w", encoding="utf-8") as handle:
        json.dump(sensitive_findings, handle, indent=2, ensure_ascii=False)

    with paths["summary"].open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    if mandatory_ids_path and mandatory_ids_path.exists():
        mandatory_ids = load_mandatory_ids(mandatory_ids_path)
        mandatory_demo = []
        class_map = {c["message_id"]: c for c in classifications}
        sensitive_map = {s["message_id"]: s for s in sensitive_findings}
        task_map: dict[str, list] = {}
        for item in tasks_events:
            task_map.setdefault(item["source_message_id"], []).append(item)

        for mid in mandatory_ids:
            row = next(m for m in messages if m["message_id"] == mid)
            mandatory_demo.append(
                {
                    "message_id": mid,
                    "timestamp": row["timestamp"],
                    "sender": row["sender"],
                    "masked_message": mask_message(row["message"]),
                    "classification": class_map.get(mid),
                    "extracted_items": task_map.get(mid, []),
                    "sensitive": sensitive_map.get(mid),
                }
            )

        demo_path = output_dir / "mandatory_demo.json"
        with demo_path.open("w", encoding="utf-8") as handle:
            json.dump(mandatory_demo, handle, indent=2, ensure_ascii=False)
        paths["mandatory_demo"] = demo_path

    return {"summary": summary, "paths": {k: str(v) for k, v in paths.items()}}
