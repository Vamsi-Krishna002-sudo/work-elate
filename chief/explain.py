"""Render a human review from the same authorised decision used by the checker."""

import re

from .decision import REMINDER_LEAD
from .agreement import read_charges
from .snapshot import Snapshot, ist_minute


def supplier_draft(desk: str, lot: str, capacity: str) -> str:
    return (
        f"To: {desk}\n\nHOLD {lot} / Temporary capacity reservation\n"
        f"Please hold {capacity} under the existing agreement and confirm receipt. "
        "This request covers capacity only."
    )


def sections(view: Snapshot, result: dict) -> dict[str, str]:
    agreement, price = result["agreement"], result["price"]
    approval, followup, plan = result["approval"], result["followup"], result["next"]
    contract = next(doc for doc in view.documents if doc["id"] == agreement["source"])
    match = re.search(r"\bto keep (\d+ buses)\b", contract["text"])
    capacity = match.group(1) if match else "the agreed capacity"
    names = {person["id"]: person["name"] for person in view.staff}
    owner = names.get(followup["owner"], followup["owner"])
    action = plan["action"]
    cutoff = agreement["cutoff"]
    recommendations = {
        "closed": "Temporary hold secured. Close the reservation follow-up.",
        "escalate": "Booking window missed. Escalate internally and arrange alternate transport.",
        "pause_contact": "Supplier contact paused. Resolve the pause internally with the VP.",
        "review_price": f"Review the cleared price. Capacity still needs a hold before {cutoff}.",
        "request_hold": f"Request a temporary hold for {capacity} before {cutoff}.",
    }
    parts = {
        "heading": f"{agreement['lot']} | {ist_minute(view.question['at'])} | {result['q']}",
        "action": recommendations[action],
    }
    lines = [
        f"Owner: {owner} [{followup['handoff'] or view.task['id']}]. "
        f"Promise {followup['state']}, due {followup['due']} [{view.task['id']}].",
    ]
    if followup["receipt"]:
        receipt = next(m for m in view.mail if m["id"] == followup["receipt"])
        lines.append(f"Delivered to {receipt['to']} at {ist_minute(receipt['at'])} "
                     f"[{receipt['id']}]. Booking deadline {cutoff}.")
    else:
        lines.append(f"No qualifying HOLD delivery to {agreement['desk']} before {cutoff} on record.")
    for mail in view.mail:
        if (mail["delivery"] in ("draft", "bounced") and mail["to"] == agreement["desk"]
                and mail["body"].startswith(f"HOLD {agreement['lot']} / ")):
            reason = "remained a draft" if mail["delivery"] == "draft" else "bounced"
            lines.append(f"Rejected [{mail['id']}]. The request {reason} and never reached the desk.")
            break

    parts["reservation"] = "\n".join(lines)
    sources = ", ".join([agreement["source"], *agreement["riders"]])
    quote = next(doc for doc in view.documents if doc["id"] == price["quote"])
    fees = read_charges(quote["text"], {"Fleet", "Dispatch"})
    mobilisation = price["year_one"] - price["annual"]
    parts["price"] = "\n".join([
        f"Annual cost in INR [{sources}]. Original {agreement['original']:,}, "
        f"current {agreement['current']:,}.",
        f"Revision {quote['revision']}: fleet {fees['Fleet']:,} plus mandatory dispatch "
        f"{fees['Dispatch']:,} totals {price['annual']:,}. Change {price['increase']:+,} "
        f"({price['bps'] / 100:+.2f}%). One-time mobilisation {mobilisation:,}. "
        f"Year one {price['year_one']:,} [{price['quote']}, {price['letter']}].",
    ])
    votes = {vote["id"]: vote["decision"] for vote in view.signoffs}
    required = "VP exception" if approval["over_limit"] else "VP approval or exception"
    status = "Price cleared" if approval["cleared"] else "Price approval pending"
    policy = next(row for row in view.policies if row["id"] == approval["policy"])
    lines = [f"{status}. Policy [{approval['policy']}] requires Finance clearance and {required}.",
             f"Limits: {policy['max_bps']/100:g}% increase and INR {policy['year_one_limit']:,} "
             f"in year one. {'Over limit' if approval['over_limit'] else 'Within limits'}."]
    for role, key in (("Finance", "finance"), ("VP", "vp")):
        vote = approval[key]
        lines.append(f"{role}: {votes[vote]} [{vote}]" if vote else f"{role}: no vote on this quote")
    if approval["instruction"]:
        contact = "VP paused supplier contact" if approval["paused"] else "No active VP contact pause"
        lines.append(f"{contact} [{approval['instruction']}].")

    parts["approval"] = "\n".join(lines)
    lines = [f"Reminder proposal: {plan['reminder']} (ledger {plan['ledger'] or 'empty'})."]
    if plan["ring"]:
        due_now = view.question["at"] >= view.task["due"] - REMINDER_LEAD
        timing = "Show now" if due_now else "Scheduled"
        lines.append(f"{timing} for {owner} (reminder time {plan['ring']}). {recommendations[action]}")
    parts["reminder"] = "\n".join(lines)
    if action == "request_hold":
        parts["draft"] = "Supplier draft for review only\n" + supplier_draft(
            agreement["desk"], agreement["lot"], capacity
        )
    return parts


def explain(view: Snapshot, result: dict) -> str:
    return "\n\n".join(sections(view, result).values())
