"""Read-only conversational tools scoped to one stored renewal and viewer."""

import json
import os
import re
import sys
from getpass import getpass
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .engine import evaluate
from .explain import sections
from .snapshot import ist_minute, snapshot


TOOLS = {
    "reservation": "Delivery proof, rejected evidence, owner, deadline or whether buses are held.",
    "price": "Quote, contract cost, dispatch, percentage change and year-one fees.",
    "approval": "Finance, VP, exceptions, authority, policy and contact restrictions.",
    "reminder": "Internal reminder proposal and schedule.",
    "draft": "Prepare supplier wording for review only.",
    "action": "Recommend the next step.",
    "changes": "What changed since the previous checkpoint?",
    "summary": "Full decision or a question spanning multiple topics.",
    "help": "Out of scope or unclear.",
}
HELP = ("Ask about the reservation, owner, price, approvals, reminder or supplier draft.\n"
        "Use /next to advance one checkpoint, /summary for evidence or /quit to exit.")
DENIED = "Access denied for this question."


def local_tool(prompt, last):
    text = prompt.casefold().strip(" ?!.")
    if text in {"why", "how come", "explain", "tell me more", "show proof"}:
        return last
    if re.search(r"\b(draft|compose|write|email the supplier)\b", text):
        return "draft"
    if re.search(r"\b(what changed|changes|since|compare snapshots)\b", text):
        return "changes"
    if re.search(r"\b(remind\w*|ring|alert)\b", text):
        return "reminder"
    if re.search(r"\b(summary|overview|everything|full decision)\b", text):
        return "summary"
    if re.search(r"\b(approv\w*|cleared|clearance|exception|finance|vp|pause\w*|contact|limit\w*|accept|sign off)\b", text):
        return "approval"
    if re.search(r"\b(price|fee\w*|cost\w*|increase|percent\w*|quote\w*|offer|pay|dispatch|8|mobilisation)\b", text):
        return "price"
    if re.search(r"\b(next|recommend\w*|what should|do now)\b", text):
        return "action"
    if re.search(r"\b(book\w*|bus\w*|reserv\w*|hold|held|owner\w*|owns|responsible|who|deadline|due|"
                 r"deliver\w*|receipt|done|secured|sent|handoff|status|evidence)\b", text):
        return "reservation"
    return "help"


def gemini_tool(prompt, last, key):
    """The model selects a topic. No record, ID, result or transcript is attached."""
    model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", model):
        raise ValueError("invalid model")
    payload = {
        "systemInstruction": {"parts": [{"text": (
            "Choose one renewal tool. Never execute actions. For short follow-ups use the "
            f"previous topic ({last}). Use help for unrelated requests."
        )}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"functionDeclarations": [
            {"name": name, "description": description} for name, description in TOOLS.items()
        ]}],
        "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
    }
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"},
    )
    request.add_unredirected_header("x-goog-api-key", key)
    with urlopen(request, timeout=12) as response:
        parts = json.load(response)["candidates"][0]["content"]["parts"]
    calls = [part["functionCall"] for part in parts if isinstance(part, dict) and "functionCall" in part]
    if (len(calls) != 1 or not isinstance(calls[0], dict) or calls[0].get("args")
            or calls[0]["name"] not in TOOLS):
        raise ValueError("invalid tool selection")
    return calls[0]["name"]


def changes(previous, current):
    if previous is None:
        return "This is the opening snapshot."
    labels = [
        ("followup", "owner", "Owner"), ("price", "quote", "Quote"),
        ("approval", "cleared", "Price clearance"), ("approval", "paused", "Contact pause"),
        ("followup", "receipt", "Delivery receipt"), ("followup", "state", "Promise status"),
        ("next", "action", "Next step"), ("next", "reminder", "Reminder"),
    ]
    changed = [label for group, key, label in labels if previous[group][key] != current[group][key]]
    return "Changed: " + ", ".join(changed) + "." if changed else "No decision changes."


class Conversation:
    def __init__(self, db, question, key=None):
        self.db = db
        self.question = question
        self.key = key
        self.last = "summary"
        self.previous = None

    def ask(self, prompt):
        view = snapshot(self.db, self.question)
        if view is None:
            self.previous = None
            return DENIED
        command = prompt.strip().casefold()
        notice = ""
        if command == "/next":
            later = self.db.execute("""
                SELECT id FROM questions WHERE org=:org AND task=:task AND viewer=:viewer
                AND at>:at ORDER BY at, id LIMIT 1
            """, dict(view.question)).fetchone()
            if later is None:
                return "Already at the last checkpoint."
            self.previous = evaluate(view)
            self.question = later["id"]
            view = snapshot(self.db, self.question)
            if view is None:
                self.previous = None
                return DENIED
            tool = "changes"
        elif command.startswith("/"):
            tool = command[1:]
        elif self.key:
            try:
                tool = gemini_tool(prompt, self.last, self.key)
            except (HTTPException, OSError, ValueError, TypeError, KeyError, IndexError) as error:
                reason = f"HTTP {error.code}" if isinstance(error, HTTPError) else "invalid or unavailable response"
                notice = f"Gemini unavailable ({reason}). Using offline tools.\n"
                tool = local_tool(prompt, self.last)
            # Recheck permissions after waiting for the provider.
            view = snapshot(self.db, self.question)
            if view is None:
                self.previous = None
                return DENIED
        else:
            tool = local_tool(prompt, self.last)
        if tool not in TOOLS or tool == "help":
            return notice + HELP
        self.last = tool
        result = evaluate(view)
        parts = sections(view, result)
        if tool == "draft":
            return notice + parts.get("draft", "No draft proposed. " + parts["action"])
        if tool == "summary":
            return notice + "\n\n".join(parts.values())
        if tool == "changes":
            body = "\n".join([changes(self.previous, result), parts["reservation"],
                              parts["price"], parts["approval"], parts["action"]])
        elif tool == "action":
            body = parts["action"] + "\n" + parts["reminder"]
        else:
            body = parts[tool]
        if tool == "reservation" and "done" in command:
            # Only attribute completion when the analyst explicitly named the comparison.
            comparison = self.db.execute("""
                SELECT id FROM chat WHERE org=? AND room=? AND at<=? AND link<>?
                AND text LIKE 'Done. Cost comparison%' ORDER BY at DESC LIMIT 1
            """, (view.task["org"], view.task["room"], view.question["at"], view.task["id"])).fetchone()
            if comparison:
                body = (f"The 'Done' message [{comparison['id']}] refers to the cost comparison. "
                        "A reservation requires delivery to the booking desk.\n" + body)
        return notice + parts["heading"] + "\n" + body


def chat(db, question, provider, ask):
    initial = snapshot(db, question)
    if initial is None:
        print(DENIED)
        return
    key = None
    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not key and sys.stdin.isatty():
            key = getpass("Gemini API key (hidden for this session): ").strip()
        if not key:
            raise ValueError("set GEMINI_API_KEY for Gemini or select offline mode")
    session = Conversation(db, question, key)
    if ask:
        print(session.ask(ask))
        return
    print(f"Chief | {provider} | {ist_minute(initial.question['at'])}")
    if key:
        print("Gemini receives your typed questions and previous topic. Slash commands run locally.")
    print(HELP)
    while True:
        try:
            prompt = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if prompt.casefold() in {"/quit", "quit", "exit"}:
            break
        if prompt:
            reply = session.ask(prompt)
            print(reply)
            if reply == DENIED:
                break
