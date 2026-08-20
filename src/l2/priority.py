"""Multi-signal priority engine with chronological updates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from src.l2.state import MessageContext, TrackedItem, _parse_ts

PRIORITY_LEVELS = ["critical", "high", "medium", "low"]


@dataclass
class PriorityDecision:
    message_id: str
    item_id: str
    priority: str
    reason: str
    signals: list[str]
    confidence: float


def _days_until(deadline: str | None, reference: datetime) -> int | None:
    if not deadline:
        return None
    try:
        due = datetime.strptime(deadline, "%Y-%m-%d")
        return (due.date() - reference.date()).days
    except ValueError:
        return None


def _score_priority(
    item: TrackedItem,
    ctx: MessageContext,
    reference: datetime,
) -> tuple[str, float, list[str], str]:
    signals: list[str] = []
    score = 0.0

    if item.status == "completed":
        return "low", 0.9, ["status_completed"], "Item is marked completed; priority lowered."

    if item.status == "cancelled":
        return "low", 0.92, ["status_cancelled"], "Item is cancelled; no action required."

    if item.status == "unclear":
        signals.append("ambiguous_status")
        score += 0.15

    if ctx.category == "action_required" or item.requires_response:
        signals.append("response_required")
        score += 0.25

    if "urgent_language" in ctx.signals:
        signals.append("urgent_follow_up")
        score += 0.35

    if item.conflicting_deadlines or "conflicting_deadline" in ctx.signals:
        signals.append("conflicting_deadline")
        score += 0.2

    if item.is_sensitive or "sensitive_content" in ctx.signals:
        signals.append("sensitive_content")
        score += 0.1

    if ctx.sender.lower() in {"project lead", "mentor", "hr team"}:
        signals.append("priority_sender")
        score += 0.15

    days = _days_until(item.latest_deadline, reference)
    if days is not None:
        if days < 0:
            signals.append("overdue")
            score += 0.45
        elif days == 0:
            signals.append("deadline_today")
            score += 0.4
        elif days == 1:
            signals.append("deadline_tomorrow")
            score += 0.3
        elif days <= 3:
            signals.append("deadline_soon")
            score += 0.2
        else:
            signals.append("deadline_future")
            score += 0.05

    if item.status == "in_progress":
        signals.append("in_progress")
        score += 0.1

    if item.status == "rescheduled":
        signals.append("rescheduled")
        score += 0.12

    if score >= 0.75:
        priority = "critical"
        reason = "Multiple urgent signals including imminent or overdue deadline."
    elif score >= 0.5:
        priority = "high"
        reason = "Action required with near-term deadline or explicit urgency."
    elif score >= 0.25:
        priority = "medium"
        reason = "Active item without immediate deadline pressure."
    else:
        priority = "low"
        reason = "Informational or low-urgency follow-up."

    if "deadline_today" in signals and "urgent_follow_up" in signals:
        reason = "The submission deadline is today and a follow-up message marks it as urgent."
    elif "overdue" in signals:
        reason = "The task is overdue based on the latest known deadline."
    elif "conflicting_deadline" in signals:
        reason = "Conflicting deadline information requires attention before acting."
    elif item.status == "rescheduled":
        reason = "Schedule changed; confirm the latest date and time."

    confidence = round(min(0.98, 0.55 + score * 0.45), 2)
    return priority, confidence, signals, reason


def compute_priority_decisions(
    contexts: list[MessageContext],
    items: dict[str, TrackedItem],
) -> list[PriorityDecision]:
    decisions: list[PriorityDecision] = []
    item_priority: dict[str, str] = {}

    for ctx in sorted(contexts, key=lambda c: _parse_ts(c.timestamp)):
        reference = _parse_ts(ctx.timestamp)
        touched: set[str] = set()

        for subject in ctx.subjects:
            from src.l2.state import _find_item

            item = _find_item(items, subject)
            if not item or item.item_id in touched:
                continue
            touched.add(item.item_id)

            priority, confidence, signals, reason = _score_priority(item, ctx, reference)
            prev = item_priority.get(item.item_id)
            if prev != priority or any(
                s in signals
                for s in (
                    "urgent_follow_up",
                    "deadline_today",
                    "overdue",
                    "conflicting_deadline",
                    "status_completed",
                    "status_cancelled",
                )
            ):
                decisions.append(
                    PriorityDecision(
                        message_id=ctx.message_id,
                        item_id=item.item_id,
                        priority=priority,
                        reason=reason,
                        signals=signals,
                        confidence=confidence,
                    )
                )
                item_priority[item.item_id] = priority
                item.status  # keep status; priority stored in decisions trail

    for item in items.values():
        if item.item_id not in item_priority:
            ctx = next(
                (c for c in contexts if c.message_id in item.related_message_ids),
                contexts[-1] if contexts else None,
            )
            if ctx:
                priority, confidence, signals, reason = _score_priority(
                    item, ctx, _parse_ts(ctx.timestamp)
                )
                decisions.append(
                    PriorityDecision(
                        message_id=ctx.message_id,
                        item_id=item.item_id,
                        priority=priority,
                        reason=reason,
                        signals=signals,
                        confidence=confidence,
                    )
                )

    return decisions


def latest_priority_by_item(decisions: list[PriorityDecision]) -> dict[str, PriorityDecision]:
    latest: dict[str, PriorityDecision] = {}
    for decision in decisions:
        latest[decision.item_id] = decision
    return latest
