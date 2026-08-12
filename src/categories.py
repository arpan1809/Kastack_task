"""Category definitions and priority order for conflict resolution."""

from enum import Enum


class Category(str, Enum):
    ACTION_REQUIRED = "action_required"
    MEETING_OR_EVENT = "meeting_or_event"
    PERSONAL_INFORMATION = "personal_information"
    GENERAL_INFORMATION = "general_information"
    PROMOTIONAL = "promotional"
    SENSITIVE_INFORMATION = "sensitive_information"


# Higher index = lower priority when scores tie.
PRIORITY_ORDER = [
    Category.SENSITIVE_INFORMATION,
    Category.PROMOTIONAL,
    Category.MEETING_OR_EVENT,
    Category.ACTION_REQUIRED,
    Category.PERSONAL_INFORMATION,
    Category.GENERAL_INFORMATION,
]

CATEGORY_LABELS = {
    Category.ACTION_REQUIRED: "Action Required",
    Category.MEETING_OR_EVENT: "Meeting or Event",
    Category.PERSONAL_INFORMATION: "Personal Information",
    Category.GENERAL_INFORMATION: "General Information",
    Category.PROMOTIONAL: "Promotional",
    Category.SENSITIVE_INFORMATION: "Sensitive Information",
}
