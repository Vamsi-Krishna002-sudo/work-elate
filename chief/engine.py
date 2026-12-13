from .agreement import resolve_agreement
from .approval import resolve_approval
from .decision import plan_next
from .followup import resolve_followup
from .pricing import resolve_price
from .snapshot import denied_result, snapshot


def answer(db, question_id):
    view = snapshot(db, question_id)
    if view is None:
        return denied_result(question_id)
    return evaluate(view)


def evaluate(view):
    agreement = resolve_agreement(view)
    price = resolve_price(view, agreement)
    approval = resolve_approval(view, agreement, price)
    followup = resolve_followup(view, agreement)
    return {
        "q": view.question["id"],
        "agreement": agreement.result(),
        "price": price,
        "approval": approval,
        "followup": followup,
        "next": plan_next(view, approval, followup),
    }
