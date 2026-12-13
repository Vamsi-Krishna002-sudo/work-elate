"""Resolve formal price clearance and the VP's separate contact instruction."""

from operator import itemgetter

from .agreement import Agreement
from .snapshot import Snapshot


def resolve_approval(view: Snapshot, agreement: Agreement, price: dict) -> dict:
    if not view.policies:
        raise ValueError(f"missing approval policy for task {view.task['id']}")
    policy = max(view.policies, key=itemgetter("at"))
    # Compare the unrounded ratio. Displayed basis points can hide a small excess.
    over_limit = (
        price["increase"] * 10_000 > policy["max_bps"] * agreement.current
        or price["year_one"] > policy["year_one_limit"]
    )

    def latest_vote(officer):
        votes = (row for row in view.signoffs
                 if row["quote"] == price["quote"] and row["by"] == officer)
        return max(votes, key=itemgetter("at"), default=None)

    vp = latest_vote(policy["vp"])
    finance = latest_vote(policy["finance"])
    valid_decisions = {"exception"} if over_limit else {"approved", "exception"}
    cleared = (
        finance is not None and finance["decision"] == "cleared"
        and vp is not None and vp["decision"] in valid_decisions
    )

    # The snapshot already restricts chat to this task and question time.
    instructions = (row for row in view.chat if row["writer"] == policy["vp"])
    instruction = max(instructions, key=itemgetter("at"), default=None)
    return {
        "policy": policy["id"],
        "vp": vp["id"] if vp else None,
        "finance": finance["id"] if finance else None,
        "over_limit": over_limit,
        "cleared": cleared,
        "instruction": instruction["id"] if instruction else None,
        "paused": instruction is not None and instruction["text"].startswith("Pause supplier contact"),
    }
