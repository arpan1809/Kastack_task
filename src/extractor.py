"""Extract tasks and calendar events from classified messages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
TIME_HHMM = re.compile(r"\b(\d{1,2}:\d{2})\b")
TIME_AMPM = re.compile(r"\b(\d{1,2}\s*(?:AM|PM))\b", re.I)
RELATIVE_TIME = re.compile(r"\b(\d{1,2}\s*PM|\d{1,2}\s*AM|afternoon|morning|evening)\b", re.I)

DEADLINE_PATTERNS = [
    re.compile(r"(?i)deadline is (\d{4}-\d{2}-\d{2})"),
    re.compile(r"(?i)due on (\d{4}-\d{2}-\d{2})"),
    re.compile(r"(?i)before (\d{4}-\d{2}-\d{2})"),
    re.compile(r"(?i)by (\d{4}-\d{2}-\d{2})"),
]

CALENDAR_UPDATE = re.compile(
    r"(?i)calendar update:\s*(.+?),\s*(\d{4}-\d{2}-\d{2})\s*at\s*(\d{1,2}:\d{2}),\s*(.+)$"
)

HAPPENS_ON = re.compile(
    r"(?i)(?:reminder:\s*)?(.+?)\s+happens on\s+(\d{4}-\d{2}-\d{2})\s+at\s+(\d{1,2}:\d{2})\s+in\s+(.+)$"
)

SCHEDULED_FOR = re.compile(
    r"(?i)(.+?)\s+is scheduled for\s+(\d{4}-\d{2}-\d{2})\s+at\s+(\d{1,2}:\d{2})\s+in\s+(.+)$"
)

JOIN_ON = re.compile(
    r"(?i)please join the\s+(.+?)\s+on\s+(\d{4}-\d{2}-\d{2}),?\s*(\d{1,2}:\d{2})\s+at\s+(.+)$"
)

AVAILABLE_FOR = re.compile(
    r"(?i)are you available for the\s+(.+?)\s+at\s+(\d{1,2}:\d{2})\s+on\s+(\d{4}-\d{2}-\d{2})\?"
    r"(?:\s*Location:\s*(.+))?$"
)

TASK_VERBS = re.compile(
    r"(?i)(?:can you (?:help\? )?|please |don'?t forget to |i need you to )?"
    r"(review the|reply to the|update the|upload the|complete the|confirm the|"
    r"renew the|pay the|email the|send the|verify the|call|back up the)\s+"
    r"(.+?)\s+(?:before|by)\s+(\d{4}-\d{2}-\d{2})"
)

TASK_VERBS_DEADLINE_SUFFIX = re.compile(
    r"(?i)(?:deadline is|due on)\s+(\d{4}-\d{2}-\d{2})"
)

TASK_VERBS_INLINE = re.compile(
    r"(?i)(?:can you (?:help\? )?|please |don'?t forget to |i need you to )?"
    r"(review the|reply to the|update the|upload the|complete the|confirm the|"
    r"renew the|pay the|email the|send the|verify the|call|back up the)\s+(.+)$"
)

VAGUE_REVIEW = re.compile(r"(?i)(?:the )?(review could be)\s+(friday afternoon)")


@dataclass
class ExtractedItem:
    item_id: str
    type: str
    title: str
    description: str | None
    deadline: str | None
    time: str | None
    person: str | None
    priority: str
    source_message_id: str
    unresolved_fields: list[str] = field(default_factory=list)


def _infer_priority(text: str) -> str:
    lower = text.lower()
    if lower.startswith("important:") or "for today:" in lower or "don't forget" in lower:
        return "high"
    if lower.startswith("just checking"):
        return "low"
    return "medium"


def _extract_person(text: str, sender: str) -> str | None:
    call_match = re.search(r"(?i)please call (\w+)", text)
    if call_match:
        return call_match.group(1)
    asked_match = re.search(r"(?i)(\w+) asked whether", text)
    if asked_match:
        return asked_match.group(1)
    return sender if sender.lower() not in {"promotions", "hr team"} else None


def _make_task(
    counter: int,
    source_message_id: str,
    title: str,
    description: str | None,
    deadline: str | None,
    time: str | None,
    person: str | None,
    priority: str,
    unresolved: list[str],
) -> ExtractedItem:
    return ExtractedItem(
        item_id=f"TASK_{counter:03d}",
        type="task",
        title=title.strip()[:120],
        description=description,
        deadline=deadline,
        time=time,
        person=person,
        priority=priority,
        source_message_id=source_message_id,
        unresolved_fields=unresolved,
    )


def _make_event(
    counter: int,
    source_message_id: str,
    title: str,
    description: str | None,
    deadline: str | None,
    time: str | None,
    person: str | None,
    priority: str,
    unresolved: list[str],
) -> ExtractedItem:
    return ExtractedItem(
        item_id=f"EVENT_{counter:03d}",
        type="event",
        title=title.strip()[:120],
        description=description,
        deadline=deadline,
        time=time,
        person=person,
        priority=priority,
        source_message_id=source_message_id,
        unresolved_fields=unresolved,
    )


def extract_items(
    message_id: str,
    sender: str,
    text: str,
    category: str,
    task_counter: int,
    event_counter: int,
) -> tuple[list[ExtractedItem], int, int]:
    items: list[ExtractedItem] = []
    priority = _infer_priority(text)
    person = _extract_person(text, sender)

    if category not in {"action_required", "meeting_or_event"}:
        return items, task_counter, event_counter

    # --- Structured events ---
    for pattern, maker in [
        (CALENDAR_UPDATE, lambda m: (m.group(1), m.group(2), m.group(3), m.group(4))),
        (HAPPENS_ON, lambda m: (m.group(1), m.group(2), m.group(3), m.group(4))),
        (SCHEDULED_FOR, lambda m: (m.group(1), m.group(2), m.group(3), m.group(4))),
        (JOIN_ON, lambda m: (m.group(1), m.group(2), m.group(3), m.group(4))),
    ]:
        match = pattern.search(text)
        if match:
            title, date, time_val, location = maker(match)
            event_counter += 1
            items.append(
                _make_event(
                    event_counter,
                    message_id,
                    title,
                    f"Location: {location.strip()}",
                    date,
                    time_val,
                    person,
                    priority,
                    [],
                )
            )
            return items, task_counter, event_counter

    avail = AVAILABLE_FOR.search(text)
    if avail:
        title, time_val, date, location = avail.group(1), avail.group(2), avail.group(3), avail.group(4)
        event_counter += 1
        desc = f"Location: {location.strip()}" if location else None
        unresolved = [] if location else ["location"]
        items.append(
            _make_event(
                event_counter,
                message_id,
                title,
                desc,
                date,
                time_val,
                person,
                priority,
                unresolved,
            )
        )
        return items, task_counter, event_counter

    # --- Vague / unresolved event ---
    vague = VAGUE_REVIEW.search(text)
    if vague:
        event_counter += 1
        items.append(
            _make_event(
                event_counter,
                message_id,
                "Review",
                text,
                None,
                "afternoon",
                person,
                "medium",
                ["deadline", "exact_date"],
            )
        )
        return items, task_counter, event_counter

    if re.search(r"(?i)let us meet sometime next week", text):
        event_counter += 1
        items.append(
            _make_event(
                event_counter,
                message_id,
                "Meeting",
                text,
                None,
                None,
                person,
                "low",
                ["deadline", "time", "location"],
            )
        )
        return items, task_counter, event_counter

    if re.search(r"(?i)event registration desk opens at", text):
        time_match = TIME_AMPM.search(text) or TIME_HHMM.search(text)
        event_counter += 1
        items.append(
            _make_event(
                event_counter,
                message_id,
                "Event registration desk opens",
                text,
                None,
                time_match.group(1) if time_match else "9 AM",
                None,
                priority,
                ["deadline"] if not ISO_DATE.search(text) else [],
            )
        )
        return items, task_counter, event_counter

    # --- Tasks with explicit deadlines ---
    deadline = None
    for pattern in DEADLINE_PATTERNS:
        match = pattern.search(text)
        if match:
            deadline = match.group(1)
            break

    task_match = TASK_VERBS.search(text)
    if not task_match:
        task_match = TASK_VERBS_INLINE.search(text)

    if task_match and category == "action_required":
        verb_part = task_match.group(1).strip()
        object_part = task_match.group(2).strip().rstrip(".")
        deadline = task_match.group(3) if task_match.lastindex and task_match.lastindex >= 3 else None

        if not deadline:
            suffix = TASK_VERBS_DEADLINE_SUFFIX.search(text)
            if suffix:
                deadline = suffix.group(1)
            else:
                for pattern in DEADLINE_PATTERNS:
                    match = pattern.search(text)
                    if match:
                        deadline = match.group(1)
                        break

        title = f"{verb_part} {object_part}".strip()
        unresolved: list[str] = []
        if not deadline:
            unresolved.append("deadline")

        task_counter += 1
        items.append(
            _make_task(
                task_counter,
                message_id,
                title,
                text,
                deadline,
                None,
                person,
                priority,
                unresolved,
            )
        )
        return items, task_counter, event_counter

    # Fallback task extraction for action messages with deadlines only
    if category == "action_required" and deadline:
        cleaned = re.sub(r"(?i)^(for today:|important:|please note:|can you help\?|just checking—|hi,|fyi:)\s*", "", text).strip()
        task_counter += 1
        items.append(
            _make_task(
                task_counter,
                message_id,
                cleaned[:80],
                text,
                deadline,
                None,
                person,
                priority,
                [],
            )
        )

    return items, task_counter, event_counter
