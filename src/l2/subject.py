"""Extract and normalize subject keys for L2 grouping and state tracking."""

from __future__ import annotations

import re

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "it", "its", "this", "that", "these", "those", "i", "you", "we", "they",
    "he", "she", "my", "your", "our", "their", "on", "in", "at", "to", "for",
    "of", "and", "or", "but", "if", "as", "by", "with", "about", "from",
    "please", "can", "could", "would", "should", "may", "might", "will",
    "have", "has", "had", "do", "does", "did", "not", "no", "yes", "any",
    "some", "all", "still", "already", "now", "later", "today", "tomorrow",
    "follow", "up", "following", "update", "additional", "confirm", "whether",
    "started", "share", "progress", "item", "concerning", "referring",
    "earlier", "request", "work", "discussed", "handled", "yet", "status",
    "latest", "check", "said", "someone", "probably", "another", "message",
    "says", "although", "listed", "another", "date", "planned", "treat",
    "urgent", "note", "due", "deadline", "although", "previously",
}

SUBJECT_EXTRACTORS: list[re.Pattern[str]] = [
    re.compile(r"(?i)following up on (.+?)(?:;|\?|$|\.)"),
    re.compile(r"(?i)can you share an update on (.+?)(?:\?|$|\.)"),
    re.compile(r"(?i)please confirm whether you started to (.+?)(?:\.|$|\?)"),
    re.compile(r"(?i)update: (.+?) has been completed"),
    re.compile(r"(?i)you can cancel (.+?);"),
    re.compile(r"(?i)cancel (.+?);"),
    re.compile(r"(?i)(?:the )?(.+?) has been moved to"),
    re.compile(r"(?i)(?:the )?(.+?) has been cancelled"),
    re.compile(r"(?i)new task: (.+?) by \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)deadline for (.+?) has been extended to"),
    re.compile(r"(?i)the deadline to (.+?) is now"),
    re.compile(r"(?i)please note that (.+?) is due on"),
    re.compile(r"(?i)any progress on the item concerning (.+?)(?:\?|$|\.)"),
    re.compile(r"(?i)please check the latest status of (.+?)(?:\.|$|\?)"),
    re.compile(r"(?i)the work we discussed about (.+?) still needs"),
    re.compile(r"(?i)has the (.+?) item been handled"),
    re.compile(r"(?i)i am referring to our earlier request about (.+?)(?:\.|$|\?)"),
    re.compile(r"(?i)confirmed: (.+?) has been completed"),
    re.compile(r"(?i)any update on (.+?)(?:\?|$|\.)"),
    re.compile(r"(?i)status request about (.+?), not a new task"),
    re.compile(r"(?i)a new (.+?) session is scheduled for"),
    re.compile(r"(?i)(?:the )?(.+?) has moved to \d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)deadline to (.+?) is now"),
    re.compile(r"(?i)(?:one message says .+?, but the latest instruction says )(.+?) is due on"),
    re.compile(r"(?i)(?:review|upload|complete|confirm|reply to|update|email|renew|pay|call|send|verify|prepare|finish|submit|share|back up) (?:the )?(.+?)(?: by | before | is due|$|\.)"),
]

EVENT_NAME_PATTERNS = [
    re.compile(r"(?i)(family dinner|mentor catch-up|internship orientation|team stand-up|"
               r"study-group session|client discussion|product demo|doctor appointment|"
               r"project review|sprint planning|technical interview|placement briefing|"
               r"AI workshop|latency-review meeting)"),
]


def normalize_subject(text: str) -> str:
    subject = text.lower().strip()
    subject = re.sub(
        r"^(follow-up:|update:|additional update:|confirmed:|please note that|the deadline to|new task:)\s*",
        "",
        subject,
    )
    subject = re.sub(r"\s+", " ", subject)
    subject = subject.strip(" .;,?!")
    subject = re.sub(r"^(the|a|an)\s+", "", subject)
    return subject


def content_tokens(text: str) -> set[str]:
    normalized = normalize_subject(text)
    tokens = re.findall(r"[a-z0-9]+", normalized)
    return {t for t in tokens if t not in STOPWORDS and len(t) > 2}


def extract_subjects(text: str) -> list[str]:
    found: list[str] = []
    for pattern in SUBJECT_EXTRACTORS:
        for match in pattern.finditer(text):
            candidate = normalize_subject(match.group(1))
            if len(candidate) >= 4 and candidate not in found:
                found.append(candidate)

    for pattern in EVENT_NAME_PATTERNS:
        match = pattern.search(text)
        if match:
            candidate = normalize_subject(match.group(1))
            if candidate not in found:
                found.append(candidate)

    if not found:
        lowered = text.lower()
        for starter in ("review the", "update the", "complete the", "confirm the",
                        "reply to the", "upload the", "email the", "renew the",
                        "pay the", "call the", "send the", "prepare the", "finish the",
                        "submit the", "share the", "verify the"):
            if starter in lowered:
                idx = lowered.index(starter)
                fragment = text[idx : idx + 80]
                candidate = normalize_subject(fragment.split(".")[0].split("?")[0])
                if len(candidate) >= 8 and candidate not in found:
                    found.append(candidate)
                break

    return found


def subject_similarity(a: str, b: str) -> float:
    na, nb = normalize_subject(a), normalize_subject(b)
    if na == nb:
        return 1.0
    if na in nb or nb in na:
        return 0.85
    ta, tb = content_tokens(na), content_tokens(nb)
    if not ta or not tb:
        return 0.0
    shared = ta & tb
    if len(shared) < 2:
        return 0.0
    return len(shared) / len(ta | tb)


def subjects_related(a: str, b: str, threshold: float = 0.45) -> bool:
    return subject_similarity(a, b) >= threshold
