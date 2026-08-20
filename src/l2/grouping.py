"""Group related messages by subject meaning and chronology."""

from __future__ import annotations

from dataclasses import dataclass

from src.l2.priority import latest_priority_by_item, PriorityDecision
from src.l2.state import TrackedItem, _find_item
from src.l2.subject import content_tokens, normalize_subject, subjects_related


@dataclass
class MessageGroup:
    group_id: str
    title: str
    related_message_ids: list[str]
    related_item_ids: list[str]
    summary: str
    status: str
    latest_deadline: str | None
    confidence: float


def _merge_messages_into_groups(
    message_subjects: dict[str, list[str]],
    message_order: list[str],
) -> list[list[str]]:
    groups: list[list[str]] = []
    group_subjects: list[str] = []

    for mid in message_order:
        subjects = message_subjects.get(mid, [])
        if not subjects:
            continue

        primary = subjects[0]
        matched_idx = None
        best_score = 0.0

        for idx, anchor in enumerate(group_subjects):
            score = 0.0
            for subj in subjects:
                if subjects_related(subj, anchor):
                    score = max(score, 0.9)
            if score > best_score:
                best_score = score
                matched_idx = idx

        if matched_idx is not None and best_score >= 0.45:
            if mid not in groups[matched_idx]:
                groups[matched_idx].append(mid)
            for subj in subjects:
                if content_tokens(subj) & content_tokens(group_subjects[matched_idx]):
                    group_subjects[matched_idx] = subj
        else:
            groups.append([mid])
            group_subjects.append(primary)

    return groups


def _status_from_item(item: TrackedItem | None) -> str:
    if not item:
        return "unclear"
    return item.status if item.status in {
        "pending", "in_progress", "completed", "rescheduled", "cancelled", "unclear"
    } else "unclear"


def _build_summary(message_ids: list[str], items: list[TrackedItem], status: str) -> str:
    if status == "completed":
        return "The item was requested, followed up on, and later confirmed as completed."
    if status == "cancelled":
        return "The item was previously active but a later message cancelled it."
    if status == "rescheduled":
        return "The schedule was updated by a later message; use the latest deadline and time."
    if status == "in_progress":
        return "Follow-up messages indicate the item is being worked on but not yet finished."
    if status == "unclear":
        return "Messages refer to the same subject but the final status remains uncertain."
    return "The item was requested and is still pending based on the latest chronological messages."


def build_message_groups(
    message_subjects: dict[str, list[str]],
    message_order: list[str],
    items: dict[str, TrackedItem],
    priorities: list[PriorityDecision],
) -> list[MessageGroup]:
    raw_groups = _merge_messages_into_groups(message_subjects, message_order)
    latest_pri = latest_priority_by_item(priorities)
    groups: list[MessageGroup] = []

    for idx, msg_ids in enumerate(raw_groups, start=1):
        linked_items: dict[str, TrackedItem] = {}
        anchor_subjects: list[str] = []

        for mid in msg_ids:
            for subj in message_subjects.get(mid, []):
                anchor_subjects.append(subj)
                item = _find_item(items, subj)
                if item:
                    linked_items[item.item_id] = item

        title = normalize_subject(anchor_subjects[0]) if anchor_subjects else f"Group {idx}"
        if linked_items:
            title = next(iter(linked_items.values())).title

        primary_item = next(iter(linked_items.values()), None)
        status = _status_from_item(primary_item)
        latest_deadline = primary_item.latest_deadline if primary_item else None

        token_sets = [content_tokens(s) for s in anchor_subjects if s]
        confidence = 0.65
        if len(msg_ids) >= 3:
            confidence += 0.1
        if linked_items:
            confidence += 0.1
        if token_sets:
            shared = set.intersection(*token_sets) if len(token_sets) > 1 else token_sets[0]
            if len(shared) >= 2:
                confidence += 0.08
        if primary_item and primary_item.item_id in latest_pri:
            if latest_pri[primary_item.item_id].priority in {"critical", "high"}:
                confidence += 0.05
        confidence = round(min(0.96, confidence), 2)

        groups.append(
            MessageGroup(
                group_id=f"GROUP_{idx:03d}",
                title=title[:120],
                related_message_ids=msg_ids,
                related_item_ids=list(linked_items.keys()),
                summary=_build_summary(msg_ids, list(linked_items.values()), status),
                status=status,
                latest_deadline=latest_deadline,
                confidence=confidence,
            )
        )

    return groups
