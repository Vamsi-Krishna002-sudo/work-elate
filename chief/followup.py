"""Evaluate the reservation promise against ownership at each delivery."""

from bisect import bisect_right
from operator import itemgetter

from .agreement import Agreement
from .snapshot import Snapshot, ist_minute


def resolve_followup(view: Snapshot, agreement: Agreement) -> dict:
    # Snapshot histories are ordered by (at, id) and end at the question time.
    accepted = [row for row in view.handoffs if row["status"] == "accepted"]
    latest = accepted[-1] if accepted else None
    task = view.task
    addresses = {person["id"]: person["email"] for person in view.staff}
    lead = addresses.get(view.question["viewer"])
    prefix = f"HOLD {agreement.lot} / "
    receipt = None

    for mail in view.mail:
        if not (
            mail["delivery"] == "delivered"
            and task["at"] <= mail["at"] < agreement.cutoff
            and mail["to"] == agreement.desk
            and mail["body"].startswith(prefix)
        ):
            continue
        # An accepted handoff applies from its timestamp, including that instant.
        count = bisect_right(accepted, mail["at"], key=itemgetter("at"))
        owner = accepted[count - 1]["to"] if count else task["owner"]
        if mail["sender"] in (addresses.get(owner), lead):
            receipt = mail
            break

    if receipt is not None:
        state = "kept" if receipt["at"] <= task["due"] else "late"
    elif view.question["at"] >= agreement.cutoff:
        state = "expired"
    elif view.question["at"] > task["due"]:
        state = "overdue"
    else:
        state = "open"

    return {
        "owner": latest["to"] if latest else task["owner"],
        "handoff": latest["id"] if latest else None,
        "due": ist_minute(task["due"]),
        "state": state,
        "receipt": receipt["id"] if receipt else None,
    }
