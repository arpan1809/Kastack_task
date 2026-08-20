"""Chronological state tracking for tasks and events across L1+L2 messages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from src.l2.subject import extract_subjects, normalize_subject, subjects_related

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
TIME_PATTERN = re.compile(r"\b(\d{1,2}:\d{2})\b")

COMPLETED_RE = re.compile(r"(?i)(?:update:|confirmed:)\s*(.+?) has been completed")
CANCEL_RE = re.compile(r"(?i)(?:you can cancel|cancel)\s*(.+?);")
RESCHEDULE_RE = re.compile(
    r"(?i)(?:the )?(.+?) has been (?:moved to|rescheduled to)\s+(\d{4}-\d{2}-\d{2})(?: at (\d{1,2}:\d{2}))?"
)
CANCELLED_EVENT_RE = re.compile(r"(?i)(?:the )?(.+?) has been cancelled")
MOVED_SIMPLE_RE = re.compile(r"(?i)(?:the )?(.+?) has moved to (\d{4}-\d{2}-\d{2})(?: at (\d{1,2}:\d{2}))?")
EXTENDED_RE = re.compile(r"(?i)deadline for (.+?) has been extended to (\d{4}-\d{2}-\d{2})")
DEADLINE_NOW_RE = re.compile(r"(?i)(?:the deadline to|deadline to) (.+?) is now (\d{4}-\d{2}-\d{2})")
CONFLICT_RE = re.compile(r"(?i)(.+?) is due on (\d{4}-\d{2}-\d{2}), although the earlier message listed another date")
NEW_TASK_RE = re.compile(r"(?i)new task: (.+?) by (\d{4}-\d{2}-\d{2})")
NEW_EVENT_RE = re.compile(
    r"(?i)(?:a new )?(.+?) (?:session )?is scheduled for (\d{4}-\d{2}-\d{2})(?: at (\d{1,2}:\d{2}))?"
)
URGENT_RE = re.compile(r"(?i)(treat this as urgent|this is urgent|deadline.*tomorrow)")
UNCLEAR_RE = re.compile(
    r"(?i)(might already be|may move|could be tomorrow|not completely sure|"
    r"cannot confirm|wait for confirmation|probably handled|may no longer be urgent)"
)


@dataclass
class TrackedItem:
    item_id: str
    item_type: str
    title: str
    subject_key: str
    status: str = "pending"
    latest_deadline: str | None = None
    latest_time: str | None = None
    related_message_ids: list[str] = field(default_factory=list)
    deadline_history: list[str] = field(default_factory=list)
    conflicting_deadlines: bool = False
    requires_response: bool = False
    is_sensitive: bool = False
    sender: str | None = None


@dataclass
class MessageContext:
    message_id: str
    timestamp: str
    sender: str
    text: str
    category: str
    subjects: list[str]
    parsed_date: str | None = None
    signals: list[str] = field(default_factory=list)


def _parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")


def _find_item(items: dict[str, TrackedItem], subject: str) -> TrackedItem | None:
    normalized = normalize_subject(subject)
    best: TrackedItem | None = None
    best_score = 0.0
    for item in items.values():
        score = 0.0
        if normalize_subject(item.subject_key) == normalized:
            score = 1.0
        elif subjects_related(item.subject_key, normalized):
            score = 0.8
        elif subjects_related(item.title, normalized):
            score = 0.75
        if score > best_score:
            best_score = score
            best = item
    return best if best_score >= 0.45 else None


def _register_item(
    items: dict[str, TrackedItem],
    counters: dict[str, int],
    item_type: str,
    title: str,
    message_id: str,
    deadline: str | None = None,
    time_val: str | None = None,
    sender: str | None = None,
) -> TrackedItem:
    subject_key = normalize_subject(title)
    existing = _find_item(items, subject_key)
    if existing:
        if message_id not in existing.related_message_ids:
            existing.related_message_ids.append(message_id)
        return existing

    prefix = "TASK" if item_type == "task" else "EVENT"
    counters[item_type] = counters.get(item_type, 0) + 1
    item_id = f"{prefix}_{counters[item_type]:03d}"
    item = TrackedItem(
        item_id=item_id,
        item_type=item_type,
        title=title.strip()[:120],
        subject_key=subject_key,
        latest_deadline=deadline,
        latest_time=time_val,
        related_message_ids=[message_id],
        deadline_history=[deadline] if deadline else [],
        sender=sender,
    )
    items[item_id] = item
    return item


def build_message_contexts(
    messages: list[dict],
    classifications: dict[str, dict],
    extracted_by_message: dict[str, list[dict]],
    sensitive_ids: set[str],
) -> list[MessageContext]:
    contexts: list[MessageContext] = []
    for row in messages:
        mid = row["message_id"]
        text = row["message"]
        subjects = extract_subjects(text)
        for item in extracted_by_message.get(mid, []):
            if item.get("title") and normalize_subject(item["title"]) not in subjects:
                subjects.append(normalize_subject(item["title"]))

        signals: list[str] = []
        if URGENT_RE.search(text):
            signals.append("urgent_language")
        if UNCLEAR_RE.search(text):
            signals.append("ambiguous_status")
        if CONFLICT_RE.search(text):
            signals.append("conflicting_deadline")
        if classifications.get(mid, {}).get("category") == "action_required":
            signals.append("action_required")
        if mid in sensitive_ids:
            signals.append("sensitive_content")

        date_match = ISO_DATE.search(text)
        contexts.append(
            MessageContext(
                message_id=mid,
                timestamp=row["timestamp"],
                sender=row["sender"],
                text=text,
                category=classifications.get(mid, {}).get("category", "general_information"),
                subjects=subjects,
                parsed_date=date_match.group(0) if date_match else None,
                signals=signals,
            )
        )
    return contexts


def apply_chronological_updates(
    contexts: list[MessageContext],
    seed_items: list[dict],
) -> dict[str, TrackedItem]:
    items: dict[str, TrackedItem] = {}
    counters: dict[str, int] = {"task": 0, "event": 0}

    for seed in seed_items:
        item_type = seed["type"]
        prefix = "TASK" if item_type == "task" else "EVENT"
        counters[item_type] = max(counters.get(item_type, 0), int(seed["item_id"].split("_")[1]))
        items[seed["item_id"]] = TrackedItem(
            item_id=seed["item_id"],
            item_type=item_type,
            title=seed["title"],
            subject_key=normalize_subject(seed["title"]),
            status="pending",
            latest_deadline=seed.get("deadline"),
            latest_time=seed.get("time"),
            related_message_ids=[seed["source_message_id"]],
            deadline_history=[seed["deadline"]] if seed.get("deadline") else [],
            sender=seed.get("person"),
        )

    for ctx in sorted(contexts, key=lambda c: _parse_ts(c.timestamp)):
        text = ctx.text
        mid = ctx.message_id

        for match in NEW_TASK_RE.finditer(text):
            title, deadline = match.group(1), match.group(2)
            item = _register_item(items, counters, "task", title, mid, deadline, sender=ctx.sender)
            item.status = "pending"
            item.requires_response = True

        for match in NEW_EVENT_RE.finditer(text):
            title, deadline, time_val = match.group(1), match.group(2), match.group(3)
            if "new task" in title.lower():
                continue
            item = _register_item(items, counters, "event", title, mid, deadline, time_val, ctx.sender)
            item.status = "pending"

        for match in COMPLETED_RE.finditer(text):
            item = _find_item(items, match.group(1))
            if item:
                item.status = "completed"
                if mid not in item.related_message_ids:
                    item.related_message_ids.append(mid)

        for match in CANCEL_RE.finditer(text):
            item = _find_item(items, match.group(1))
            if item:
                item.status = "cancelled"
                if mid not in item.related_message_ids:
                    item.related_message_ids.append(mid)

        for pattern in (RESCHEDULE_RE, MOVED_SIMPLE_RE):
            for match in pattern.finditer(text):
                item = _find_item(items, match.group(1))
                if item:
                    item.status = "rescheduled"
                    item.latest_deadline = match.group(2)
                    item.latest_time = match.group(3) if match.lastindex and match.lastindex >= 3 else item.latest_time
                    if item.latest_deadline and item.latest_deadline not in item.deadline_history:
                        item.deadline_history.append(item.latest_deadline)
                    if mid not in item.related_message_ids:
                        item.related_message_ids.append(mid)

        for match in CANCELLED_EVENT_RE.finditer(text):
            item = _find_item(items, match.group(1))
            if item:
                item.status = "cancelled"
                if mid not in item.related_message_ids:
                    item.related_message_ids.append(mid)

        for match in EXTENDED_RE.finditer(text):
            item = _find_item(items, match.group(1))
            if item:
                item.latest_deadline = match.group(2)
                item.deadline_history.append(match.group(2))
                item.status = "in_progress" if item.status == "pending" else item.status
                if mid not in item.related_message_ids:
                    item.related_message_ids.append(mid)

        for match in DEADLINE_NOW_RE.finditer(text):
            item = _find_item(items, match.group(1))
            if item:
                new_deadline = match.group(2)
                if item.latest_deadline and item.latest_deadline != new_deadline:
                    item.conflicting_deadlines = True
                item.latest_deadline = new_deadline
                item.deadline_history.append(new_deadline)
                if mid not in item.related_message_ids:
                    item.related_message_ids.append(mid)

        for match in CONFLICT_RE.finditer(text):
            item = _find_item(items, match.group(1))
            if item:
                item.conflicting_deadlines = True
                item.latest_deadline = match.group(2)
                item.deadline_history.append(match.group(2))
                if mid not in item.related_message_ids:
                    item.related_message_ids.append(mid)

        if "follow-up" in text.lower() or "any update" in text.lower() or "any progress" in text.lower():
            for subject in ctx.subjects:
                item = _find_item(items, subject)
                if item and item.status == "pending":
                    item.status = "in_progress"
                    item.requires_response = True
                    if mid not in item.related_message_ids:
                        item.related_message_ids.append(mid)

        if UNCLEAR_RE.search(text):
            for subject in ctx.subjects:
                item = _find_item(items, subject)
                if item:
                    item.status = "unclear"
                    if mid not in item.related_message_ids:
                        item.related_message_ids.append(mid)

        if ctx.category == "action_required" and not ctx.subjects:
            ctx.subjects = extract_subjects(text)

        for subject in ctx.subjects:
            item = _find_item(items, subject)
            if item is None and len(normalize_subject(subject)) >= 6:
                item = _register_item(items, counters, "task", subject, mid, sender=ctx.sender)
            elif item and mid not in item.related_message_ids:
                item.related_message_ids.append(mid)

        if "sensitive_content" in ctx.signals:
            for subject in ctx.subjects:
                item = _find_item(items, subject)
                if item:
                    item.is_sensitive = True

    return items
