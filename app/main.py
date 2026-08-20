"""Flask web demo for the message intelligence pipeline."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Ensure project root is on sys.path when running: python app/main.py
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from flask import Flask, jsonify, render_template, request

from src.classifier import classify_message
from src.extractor import extract_items
from src.pipeline import load_messages, run_pipeline
from src.sensitive import detect_sensitive, mask_message

OUTPUT_DIR = BASE_DIR / "output"
L2_OUTPUT_DIR = OUTPUT_DIR / "l2"
DATASET_DIR = Path(os.environ.get("DATASET_DIR", BASE_DIR / "L1_Candidate_Dataset"))
L2_DATASET_DIR = Path(os.environ.get("L2_DATASET_DIR", BASE_DIR / "L2_Candidate_Dataset"))
MESSAGES_PATH = DATASET_DIR / "messages.csv"
MANDATORY_PATH = DATASET_DIR / "mandatory_demo_ids.csv"
L2_MESSAGES_PATH = L2_DATASET_DIR / "l2_messages.csv"

app = Flask(__name__)


def _ensure_outputs() -> None:
    if not (OUTPUT_DIR / "classifications.json").exists() and MESSAGES_PATH.exists():
        run_pipeline(MESSAGES_PATH, OUTPUT_DIR, MANDATORY_PATH)


def _load_l2_json(name: str) -> list | dict:
    path = L2_OUTPUT_DIR / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _load_json(name: str) -> list | dict:
    path = OUTPUT_DIR / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _ensure_l2_outputs() -> None:
    if (L2_OUTPUT_DIR / "priorities.json").exists():
        return
    if MESSAGES_PATH.exists() and L2_MESSAGES_PATH.exists():
        from src.l2.pipeline import run_l2_pipeline

        run_l2_pipeline(
            MESSAGES_PATH,
            L2_MESSAGES_PATH,
            OUTPUT_DIR,
            demo_messages_path=L2_DATASET_DIR / "l2_demo_messages.csv"
            if (L2_DATASET_DIR / "l2_demo_messages.csv").exists()
            else None,
            demo_queries_path=L2_DATASET_DIR / "l2_demo_queries.csv"
            if (L2_DATASET_DIR / "l2_demo_queries.csv").exists()
            else None,
        )


@app.route("/")
def index():
    _ensure_outputs()
    _ensure_l2_outputs()
    summary = _load_json("summary.json")
    mandatory = _load_json("mandatory_demo.json")
    return render_template(
        "index.html",
        summary=summary,
        mandatory_count=len(mandatory) if isinstance(mandatory, list) else 0,
    )


@app.route("/api/summary")
def api_summary():
    _ensure_outputs()
    summary = _load_json("summary.json")
    if not summary.get("classification_counts"):
        data = _load_json("classifications.json")
        if isinstance(data, list):
            counts: dict[str, int] = {}
            for row in data:
                cat = row.get("category", "")
                counts[cat] = counts.get(cat, 0) + 1
            summary["classification_counts"] = counts
    return jsonify(summary)


@app.route("/api/classifications")
def api_classifications():
    _ensure_outputs()
    category = request.args.get("category")
    data = _load_json("classifications.json")
    if category:
        data = [row for row in data if row.get("category") == category]
    limit = request.args.get("limit", type=int)
    if limit:
        data = data[:limit]
    return jsonify(data)


@app.route("/api/tasks-events")
def api_tasks_events():
    _ensure_outputs()
    item_type = request.args.get("type")
    data = _load_json("tasks_events.json")
    if item_type:
        data = [row for row in data if row.get("type") == item_type]
    return jsonify(data)


@app.route("/api/sensitive")
def api_sensitive():
    _ensure_outputs()
    return jsonify(_load_json("sensitive_detections.json"))


@app.route("/api/mandatory")
def api_mandatory():
    _ensure_outputs()
    return jsonify(_load_json("mandatory_demo.json"))


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    payload = request.get_json(silent=True) or {}
    message_id = payload.get("message_id", "CUSTOM")
    sender = payload.get("sender", "Unknown")
    text = payload.get("message", "").strip()
    if not text:
        return jsonify({"error": "message text is required"}), 400

    classification = classify_message(message_id, sender, text)
    items, _, _ = extract_items(message_id, sender, text, classification.category, 0, 0)
    finding = detect_sensitive(message_id, text)

    return jsonify(
        {
            "message_id": message_id,
            "masked_message": mask_message(text),
            "classification": {
                "category": classification.category,
                "confidence": classification.confidence,
                "reason": classification.reason,
            },
            "extracted_items": [
                {k: v for k, v in item.__dict__.items() if k != "unresolved_fields" or v}
                for item in items
            ],
            "sensitive": finding.__dict__ if finding else None,
        }
    )


@app.route("/api/message/<message_id>")
def api_message(message_id: str):
    _ensure_outputs()
    if not MESSAGES_PATH.exists():
        return jsonify({"error": "dataset not available on server"}), 404

    messages = load_messages(MESSAGES_PATH)
    row = next((m for m in messages if m["message_id"] == message_id), None)
    if not row:
        return jsonify({"error": "message not found"}), 404

    classification = classify_message(row["message_id"], row["sender"], row["message"])
    items, _, _ = extract_items(
        row["message_id"], row["sender"], row["message"], classification.category, 0, 0
    )
    finding = detect_sensitive(row["message_id"], row["message"])

    return jsonify(
        {
            "message_id": row["message_id"],
            "timestamp": row["timestamp"],
            "sender": row["sender"],
            "masked_message": mask_message(row["message"]),
            "classification": {
                "category": classification.category,
                "confidence": classification.confidence,
                "reason": classification.reason,
            },
            "extracted_items": [item.__dict__ for item in items],
            "sensitive": finding.__dict__ if finding else None,
        }
    )


@app.route("/api/l2/summary")
def api_l2_summary():
    _ensure_l2_outputs()
    return jsonify(_load_l2_json("summary.json"))


@app.route("/api/l2/priorities")
def api_l2_priorities():
    _ensure_l2_outputs()
    level = request.args.get("priority")
    data = _load_l2_json("priorities.json")
    if level:
        data = [row for row in data if row.get("priority") == level]
    limit = request.args.get("limit", type=int, default=50)
    return jsonify(data[:limit])


@app.route("/api/l2/groups")
def api_l2_groups():
    _ensure_l2_outputs()
    data = _load_l2_json("groups.json")
    limit = request.args.get("limit", type=int, default=30)
    return jsonify(data[:limit])


@app.route("/api/l2/privacy")
def api_l2_privacy():
    _ensure_l2_outputs()
    route = request.args.get("route")
    data = _load_l2_json("privacy_routing.json")
    if route:
        data = [row for row in data if row.get("route") == route]
    limit = request.args.get("limit", type=int, default=30)
    return jsonify(data[:limit])


@app.route("/api/l2/benchmark")
def api_l2_benchmark():
    _ensure_l2_outputs()
    return jsonify(_load_l2_json("benchmark_report.json"))


@app.route("/api/l2/demo-answers")
def api_l2_demo_answers():
    _ensure_l2_outputs()
    return jsonify(_load_l2_json("assistant_answers.json"))


@app.route("/api/l2/ask", methods=["POST"])
def api_l2_ask():
    _ensure_l2_outputs()
    payload = request.get_json(silent=True) or {}
    query = (payload.get("query") or "").strip()
    if not query:
        return jsonify({"error": "query is required"}), 400

    cached = _load_l2_json("assistant_answers.json")
    if isinstance(cached, list):
        for row in cached:
            if row.get("query", "").lower() == query.lower():
                return jsonify(row)

    return jsonify(
        {
            "query": query,
            "answer": "Insufficient evidence: run the pipeline locally or use a preloaded demo query.",
            "insufficient_evidence": True,
            "reason": "Live L2 answering requires local dataset; use demo queries endpoint on cloud.",
        }
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
