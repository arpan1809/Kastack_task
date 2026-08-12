"""Rule-based message classifier with confidence scoring."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.categories import PRIORITY_ORDER, Category
from src.sensitive import has_sensitive_content

PROMO_SENDERS = {"promotions"}

SENSITIVE_KEYWORDS = re.compile(
    r"(?i)(password|otp|token|recovery code|card number|bank account|"
    r"home address|login details|sign in to the test account|contact me on \d)"
)

PROMO_KEYWORDS = re.compile(
    r"(?i)(discount|flash sale|cashback|premium plan|limited-time|"
    r"exclusive benefits|use code save|coupon expires|buy one course|festival discount|"
    r"off selected|food-delivery coupon|movie tickets today)"
)

MEETING_PATTERNS = [
    re.compile(r"(?i)calendar update:"),
    re.compile(r"(?i)scheduled for \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)(?:please )?join the .+ on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)(?:reminder: )?.+ happens on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)are you available for the .+ at \d{1,2}:\d{2} on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)internship orientation on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)team stand-up, \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)study-group session on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)sprint planning happens on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)doctor appointment happens on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)mentor catch-up happens on \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)product demo is scheduled for \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)client discussion is scheduled for \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)project review is scheduled for \d{4}-\d{2}-\d{2}"),
]

VAGUE_EVENT_PATTERNS = [
    re.compile(r"(?i)(?:the )?review could be (?:on )?friday afternoon"),
    re.compile(r"(?i)let us meet sometime next week"),
    re.compile(r"(?i)event registration desk opens at"),
]

ACTION_PATTERNS = [
    re.compile(r"(?i)can you (?:help\? )?(?:update|review|send|reply|call|confirm|upload|complete|verify|renew|pay|email|back up)"),
    re.compile(r"(?i)please (?:reply|join|complete|confirm|call|upload|send)"),
    re.compile(r"(?i)don'?t forget to"),
    re.compile(r"(?i)i need you to"),
    re.compile(r"(?i)(?:deadline is|due on|before \d{4}-\d{2}-\d{2}|by \d{4}-\d{2}-\d{2})"),
    re.compile(r"(?i)complete the .+ (?:by|is due)"),
    re.compile(r"(?i)if possible, review the file before the meeting"),
]

PERSONAL_PATTERNS = [
    re.compile(r"(?i)for my profile"),
    re.compile(r"(?i)personal note:"),
    re.compile(r"(?i)remember that i"),
    re.compile(r"(?i)remember that my"),
    re.compile(r"(?i)my emergency contact"),
    re.compile(r"(?i)my favourite language"),
    re.compile(r"(?i)i am vegetarian"),
    re.compile(r"(?i)i live near"),
    re.compile(r"(?i)i usually study"),
    re.compile(r"(?i)i prefer (?:morning|evening|receiving)"),
    re.compile(r"(?i)i might prefer evening meetings"),
    re.compile(r"(?i)my recent test result"),
    re.compile(r"(?i)my t-shirt size"),
    re.compile(r"(?i)drink coffee without sugar"),
]

GENERAL_PATTERNS = [
    re.compile(r"(?i)^(fyi:|quick update:|one more thing:|important:|please note:|for today:|just checking—|hi,|can you help\?)"),
    re.compile(r"(?i)(?:is|are|was|were) (?:now )?available"),
    re.compile(r"(?i)the .+ (?:is|was|will be|closes|opens|changed|reorganized|under maintenance)"),
    re.compile(r"(?i)tomorrow is a public holiday"),
    re.compile(r"(?i)weather forecast"),
    re.compile(r"(?i)webinar recording"),
    re.compile(r"(?i)training material is on the portal"),
]


@dataclass
class ClassificationResult:
    message_id: str
    category: str
    confidence: float
    reason: str


def _score_patterns(text: str, patterns: list[re.Pattern[str]], weight: float = 1.0) -> float:
    hits = sum(1 for p in patterns if p.search(text))
    if hits == 0:
        return 0.0
    return min(0.95, 0.55 + hits * 0.15 * weight)


def _build_reason(category: Category, text: str, sender: str) -> str:
    lower = text.lower()
    if category == Category.SENSITIVE_INFORMATION:
        if "password" in lower or "otp" in lower:
            return "Message contains credentials or authentication codes."
        if "card number" in lower or "bank account" in lower:
            return "Message exposes payment or financial identifiers."
        if "home address" in lower:
            return "Message contains a private residential address."
        if "token" in lower or "recovery code" in lower:
            return "Message includes access tokens or recovery secrets."
        if "login details" in lower:
            return "Message references login credentials."
        return "Message contains data that should be treated as sensitive."

    if category == Category.PROMOTIONAL:
        if sender.lower() in PROMO_SENDERS:
            return f"Sender '{sender}' is a promotional source with marketing content."
        return "Message advertises discounts, sales, or promotional offers."

    if category == Category.MEETING_OR_EVENT:
        if any(p.search(text) for p in VAGUE_EVENT_PATTERNS):
            return "Message references a possible event but lacks a complete schedule."
        if "calendar update" in lower:
            return "Message is a calendar update with event date and time."
        if "scheduled for" in lower or "happens on" in lower:
            return "Message schedules a meeting or event with date/time details."
        if "join the" in lower or "orientation" in lower:
            return "Message invites the recipient to a scheduled session."
        if "available for the" in lower:
            return "Message proposes a meeting slot with date, time, and location."
        return "Message describes a meeting, appointment, or calendar event."

    if category == Category.ACTION_REQUIRED:
        if "deadline" in lower or "due on" in lower or re.search(r"before \d{4}-\d{2}-\d{2}", text):
            return "Sender requests an action with an explicit or implied deadline."
        if lower.startswith("can you") or "please reply" in lower or "don't forget" in lower:
            return "Sender asks the recipient to perform a specific task."
        if "i need you to" in lower:
            return "Sender assigns a direct responsibility to the recipient."
        return "Message contains an actionable request."

    if category == Category.PERSONAL_INFORMATION:
        if "for my profile" in lower or "personal note" in lower:
            return "Message shares personal profile or preference details."
        if "remember that" in lower:
            return "Message records a personal preference for future reference."
        if "emergency contact" in lower or "test result" in lower:
            return "Message contains personal health or contact information."
        return "Message shares non-actionable personal details about the sender."

    if "fyi" in lower or "quick update" in lower:
        return "Message provides informational updates without requiring action."
    if "important:" in lower and not any(p.search(text) for p in ACTION_PATTERNS[:4]):
        return "Message shares noteworthy information without a direct task."
    return "Message conveys general status or informational content."


def classify_message(message_id: str, sender: str, text: str) -> ClassificationResult:
    scores: dict[Category, float] = {cat: 0.0 for cat in Category}

    if has_sensitive_content(text) or SENSITIVE_KEYWORDS.search(text):
        scores[Category.SENSITIVE_INFORMATION] = 0.92

    if sender.lower() in PROMO_SENDERS or PROMO_KEYWORDS.search(text):
        scores[Category.PROMOTIONAL] = max(scores[Category.PROMOTIONAL], 0.88)

    meeting_score = _score_patterns(text, MEETING_PATTERNS, weight=1.2)
    vague_score = _score_patterns(text, VAGUE_EVENT_PATTERNS, weight=0.8)
    scores[Category.MEETING_OR_EVENT] = max(meeting_score, vague_score)

    action_score = _score_patterns(text, ACTION_PATTERNS, weight=1.1)
    if text.lower().startswith("can you help?") and PROMO_KEYWORDS.search(text):
        action_score *= 0.3
    scores[Category.ACTION_REQUIRED] = action_score

    scores[Category.PERSONAL_INFORMATION] = _score_patterns(text, PERSONAL_PATTERNS, weight=1.0)

    general_score = _score_patterns(text, GENERAL_PATTERNS, weight=0.7)
    if max(scores.values()) < 0.5:
        general_score = max(general_score, 0.62)
    scores[Category.GENERAL_INFORMATION] = general_score

    best_score = max(scores.values())
    top_categories = [cat for cat, score in scores.items() if score == best_score]

    if len(top_categories) == 1:
        winner = top_categories[0]
    else:
        winner = min(top_categories, key=lambda c: PRIORITY_ORDER.index(c))

    confidence = round(min(0.98, best_score if best_score > 0 else 0.55), 2)
    reason = _build_reason(winner, text, sender)

    return ClassificationResult(
        message_id=message_id,
        category=winner.value,
        confidence=confidence,
        reason=reason,
    )
