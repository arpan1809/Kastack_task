"""Privacy-aware routing for queries and message processing."""

from __future__ import annotations

from dataclasses import dataclass

from src.sensitive import detect_sensitive, mask_message

ROUTE_LOCAL = "process_locally"
ROUTE_CONFIRM = "require_confirmation"
ROUTE_BLOCK = "block_external"


@dataclass
class PrivacyRouteDecision:
    message_id: str
    route: str
    risk: str
    reason: str
    sensitivity_type: str | None
    masked_text: str


def route_message(message_id: str, text: str) -> PrivacyRouteDecision:
    finding = detect_sensitive(message_id, text)
    masked = mask_message(text)

    if not finding:
        return PrivacyRouteDecision(
            message_id=message_id,
            route=ROUTE_LOCAL,
            risk="low",
            reason="No sensitive patterns detected; safe for local processing.",
            sensitivity_type=None,
            masked_text=masked,
        )

    if finding.risk == "high" or finding.recommended_action == "do_not_store":
        return PrivacyRouteDecision(
            message_id=message_id,
            route=ROUTE_BLOCK,
            risk=finding.risk,
            reason="High-risk sensitive content must not be sent to external services or stored.",
            sensitivity_type=finding.sensitivity_type,
            masked_text=finding.masked_text,
        )

    if finding.recommended_action == "ask_for_confirmation":
        return PrivacyRouteDecision(
            message_id=message_id,
            route=ROUTE_CONFIRM,
            risk=finding.risk,
            reason="Medium-risk personal data requires explicit confirmation before processing.",
            sensitivity_type=finding.sensitivity_type,
            masked_text=finding.masked_text,
        )

    return PrivacyRouteDecision(
        message_id=message_id,
        route=ROUTE_BLOCK,
        risk=finding.risk,
        reason="Sensitive credential reference detected; block external processing.",
        sensitivity_type=finding.sensitivity_type,
        masked_text=finding.masked_text,
    )


def route_query(query: str, linked_sensitive: bool = False) -> PrivacyRouteDecision:
    finding = detect_sensitive("QUERY", query)
    if finding and finding.risk == "high":
        return PrivacyRouteDecision(
            message_id="QUERY",
            route=ROUTE_BLOCK,
            risk=finding.risk,
            reason="Query references high-risk sensitive content.",
            sensitivity_type=finding.sensitivity_type,
            masked_text=mask_message(query),
        )
    if linked_sensitive:
        return PrivacyRouteDecision(
            message_id="QUERY",
            route=ROUTE_CONFIRM,
            risk="medium",
            reason="Retrieved evidence includes sensitive-linked messages; confirm before sharing.",
            sensitivity_type=None,
            masked_text=mask_message(query),
        )
    return PrivacyRouteDecision(
        message_id="QUERY",
        route=ROUTE_LOCAL,
        risk="low",
        reason="Query can be answered from local structured indexes.",
        sensitivity_type=None,
        masked_text=query,
    )
