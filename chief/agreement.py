"""Resolve a signed agreement and its effective amendments from a scoped snapshot."""

import re
from dataclasses import dataclass
from datetime import timedelta

from .ingest import EPOCH, utc_micros
from .snapshot import IST, Snapshot


@dataclass(frozen=True)
class Agreement:
    source: str
    riders: tuple[str, ...]
    lot: str
    supplier: str
    desk: str
    cutoff: int
    original: int
    current: int

    def result(self):
        cutoff = EPOCH + timedelta(microseconds=self.cutoff)
        return {
            "source": self.source,
            "riders": list(self.riders),
            "lot": self.lot,
            "desk": self.desk,
            "cutoff": cutoff.astimezone(IST).isoformat(timespec="minutes"),
            "original": self.original,
            "current": self.current,
        }


def read_charges(text: str, recurring: set[str], *, once: tuple[str, ...] = ()) -> dict[str, int]:
    """Annualise recurring INR amounts and preserve explicitly requested one-time fees."""
    charges = {}
    for line in text.splitlines():
        label, _, terms = line.partition("|")
        label = label.strip()
        if label not in recurring and label not in once:
            continue
        match = re.fullmatch(r"\s*INR\s+(\d+(?:,\d+)*)\s*\|\s*(month|year|once)\s*", terms)
        if not match or label in charges:
            raise ValueError(f"invalid or repeated charge for {label}")
        amount, unit = match.groups()
        if (unit == "once") != (label in once):
            raise ValueError(f"unexpected billing period for {label}")
        charges[label] = int(amount.replace(",", "")) * (12 if unit == "month" else 1)
    return charges


def resolve_agreement(view: Snapshot) -> Agreement:
    source = view.task["source"]
    contract = None
    riders = {}
    # The snapshot already limits recorded and effective dates to the question time.
    for doc in view.documents:
        if doc["status"] != "signed":
            continue
        if doc["kind"] == "agreement" and doc["id"] == source:
            contract = doc
        elif doc["kind"] == "amendment" and doc["parent"] == source:
            series = doc["series"]
            if not series:
                raise ValueError(f"missing series on {doc['id']}")
            if series not in riders or doc["at"] > riders[series]["at"]:
                riders[series] = doc
    if contract is None:
        raise ValueError(f"no eligible signed agreement for task {view.task['id']}")

    text = contract["text"]
    schedule = re.search(r"\bSchedule\s+(\S+?)\.(?=\s|$)", text)
    sender = re.search(r"\bOnly offers from\s+(\S+@\S+)\s+count\b", text)
    booking = re.search(r"\bWrite to\s+(\S+@\S+)\s+before\s+(\S+)", text)
    charges = read_charges(text, {"Fleet"})
    if not (schedule and sender and booking and "Fleet" in charges):
        raise ValueError(f"incomplete agreement terms on {source}")
    original = current = charges["Fleet"]
    for rider in riders.values():
        changes = read_charges(rider["text"], {"Standby vehicles", "Service credit"})
        current += changes.get("Standby vehicles", 0) - changes.get("Service credit", 0)

    return Agreement(
        source=source,
        riders=tuple(sorted(doc["id"] for doc in riders.values())),
        lot=schedule.group(1),
        supplier=sender.group(1),
        desk=booking.group(1),
        cutoff=utc_micros(booking.group(2)),
        original=original,
        current=current,
    )
