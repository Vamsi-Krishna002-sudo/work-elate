"""Propose the next action and reminder against a read-only ledger."""

from .snapshot import Snapshot, ist_minute

REMINDER_LEAD = 15 * 60 * 1_000_000


def next_action(approval: dict, followup: dict) -> str:
    if followup["receipt"] is not None:
        return "closed"
    if followup["state"] == "expired":
        return "escalate"
    if approval["paused"]:
        return "pause_contact"
    if approval["cleared"]:
        return "review_price"
    return "request_hold"


def plan_next(view: Snapshot, approval: dict, followup: dict) -> dict:
    action = next_action(approval, followup)
    latest = view.reminders[-1] if view.reminders else None
    live = latest is not None and latest["status"] == "open"
    ring = None
    if action in ("closed", "escalate"):
        reminder = "cancel" if live else "none"
    else:
        scheduled = view.task["due"] - REMINDER_LEAD
        ring = ist_minute(scheduled)
        if not live:
            reminder = "create"
        elif latest["owner"] == followup["owner"] and latest["due"] == scheduled:
            reminder = "keep"
        else:
            reminder = "replace"
    return {
        "action": action,
        "reminder": reminder,
        "ring": ring,
        "ledger": latest["id"] if latest else None,
    }
