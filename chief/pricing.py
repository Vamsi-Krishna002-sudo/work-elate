"""Select an authenticated supplier quote and calculate its annual impact."""

from .agreement import Agreement, read_charges
from .snapshot import Snapshot


def basis_points(increase: int, current: int) -> int:
    if current <= 0:
        raise ValueError("current annual charge must be positive")
    whole, remainder = divmod(abs(increase) * 10_000, current)
    if 2 * remainder >= current:
        whole += 1
    return -whole if increase < 0 else whole


def resolve_price(view: Snapshot, agreement: Agreement) -> dict:
    # The snapshot excludes future, ineffective and withdrawn documents.
    quotes = {
        doc["id"]: doc for doc in view.documents
        if doc["kind"] == "quotation" and doc["status"] == "issued"
        and doc["parent"] == agreement.source and doc["lot"] == agreement.lot
        and doc["revision"] is not None
    }
    letters = {
        mail["id"]: mail for mail in view.mail
        if mail["delivery"] == "received" and mail["sender"] == agreement.supplier
    }
    candidates = (
        (quotes[link["document_id"]], letters[link["mail_id"]])
        for link in view.attachments
        if link["document_id"] in quotes and link["mail_id"] in letters
    )
    selected = max(candidates, key=lambda pair: (pair[0]["revision"], pair[1]["at"]),
                   default=None)
    if selected is None:
        raise ValueError(f"no eligible supplier quotation for task {view.task['id']}")
    quote, letter = selected
    charges = read_charges(quote["text"], {"Fleet", "Dispatch"}, once=("Mobilisation",))
    if not {"Fleet", "Dispatch", "Mobilisation"} <= charges.keys():
        raise ValueError(f"incomplete charges on quotation {quote['id']}")
    annual = charges["Fleet"] + charges["Dispatch"]
    increase = annual - agreement.current
    return {
        "quote": quote["id"],
        "letter": letter["id"],
        "annual": annual,
        "increase": increase,
        "bps": basis_points(increase, agreement.current),
        "year_one": annual + charges["Mobilisation"],
    }
