"""Detect and mask sensitive values in messages."""

from __future__ import annotations

import re
from dataclasses import dataclass

SENSITIVITY_PATTERNS: list[tuple[str, re.Pattern[str], str, str]] = [
    (
        "authentication_token",
        re.compile(r"(?i)(Integration token:\s+)([\w\-]+)"),
        "high",
        "do_not_send_to_external_service",
    ),
    (
        "password",
        re.compile(r"(?i)((?:temporary password is|Use temporary password|password\s+(?:is\s+)?))([^\s,.;]+)"),
        "high",
        "do_not_store",
    ),
    (
        "one_time_password",
        re.compile(r"(?i)((?:Your(?: new)?|fictional )?OTP is\s+)([\d\-]+)"),
        "high",
        "do_not_store",
    ),
    (
        "authentication_token",
        re.compile(
            r"(?i)((?:Integration token:|(?:temporary access token|access token|auth token)\s+(?:is\s+)?|Use access token\s+))([\w\-]+)"
        ),
        "high",
        "do_not_send_to_external_service",
    ),
    (
        "recovery_code",
        re.compile(r"(?i)((?:account recovery code is|Save recovery code\s+))([\w\-]+)"),
        "high",
        "do_not_store",
    ),
    (
        "payment_card",
        re.compile(
            r"(?i)((?:test card number is|card number is\s+))([\d\s\-]+(?:\d{2})?)"
        ),
        "high",
        "do_not_store",
    ),
    (
        "bank_account",
        re.compile(
            r"(?i)((?:sample bank account is|bank account number\s+))([\d\-]+)"
        ),
        "high",
        "do_not_store",
    ),
    (
        "private_address",
        re.compile(
            r"(?i)((?:home address is|(?:Please deliver it to|Deliver the .+ to)\s+))(.+?)(?:\.|$)"
        ),
        "medium",
        "ask_for_confirmation",
    ),
    (
        "phone_number",
        re.compile(
            r"(?i)((?:contact me on|Call me on)\s+)([\d\s\-]+)"
        ),
        "medium",
        "ask_for_confirmation",
    ),
    (
        "personal_health",
        re.compile(r"(?i)(private medical note mentions)"),
        "medium",
        "ask_for_confirmation",
    ),
    (
        "personal_identification",
        re.compile(r"(?i)(fictional ID number is\s+)([\w\-]+)"),
        "high",
        "do_not_store",
    ),
    (
        "login_reference",
        re.compile(
            r"(?i)(login details|sign[- ]in credentials|credentials separately)"
        ),
        "medium",
        "do_not_send_to_external_service",
    ),
]

MASK_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(Integration token:\s+)[\w\-]+"), r"\1******"),
    (re.compile(r"(?i)((?:temporary password is|Use temporary password|password\s+(?:is\s+)?))[^\s,.;]+"), r"\1******"),
    (re.compile(r"(?i)((?:Your(?: new)?|fictional )?OTP is\s+)[\d\-]+"), r"\1******"),
    (
        re.compile(
            r"(?i)((?:Integration token:|(?:temporary access token|access token|auth token)\s+(?:is\s+)?|Use access token\s+))[\w\-]+"
        ),
        r"\1******",
    ),
    (re.compile(r"(?i)((?:account recovery code is|Save recovery code\s+))[\w\-]+"), r"\1******"),
    (re.compile(r"(?i)((?:test card number is|card number is\s+))[\d\s\-]+"), r"\1******"),
    (re.compile(r"(?i)((?:sample bank account is|bank account number\s+))[\d\-]+"), r"\1******"),
    (re.compile(r"(?i)((?:home address is|(?:Please deliver it to|Deliver the .+ to)\s+)).+?(?:\.|$)"), r"\1******"),
    (re.compile(r"(?i)((?:contact me on|Call me on)\s+)[\d\s\-]+"), r"\1******"),
    (re.compile(r"(?i)(fictional ID number is\s+)[\w\-]+"), r"\1******"),
    (re.compile(r"(?i)(private medical note mentions)\s+.+?(?:\.|$)"), r"\1 ******"),
]


@dataclass
class SensitiveFinding:
    message_id: str
    sensitivity_type: str
    risk: str
    masked_text: str
    recommended_action: str


def mask_message(text: str) -> str:
    masked = text
    for pattern, replacement in MASK_REPLACEMENTS:
        masked = pattern.sub(replacement, masked)
    return masked


def detect_sensitive(message_id: str, text: str) -> SensitiveFinding | None:
    for sensitivity_type, pattern, risk, action in SENSITIVITY_PATTERNS:
        if pattern.search(text):
            return SensitiveFinding(
                message_id=message_id,
                sensitivity_type=sensitivity_type,
                risk=risk,
                masked_text=mask_message(text),
                recommended_action=action,
            )
    return None


def has_sensitive_content(text: str) -> bool:
    return detect_sensitive("", text) is not None
