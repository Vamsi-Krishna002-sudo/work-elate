"""Local browser chat for the Pune renewal. No external services required."""
import argparse
import json
import secrets
import tempfile
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .agent import Conversation, HELP
from .ingest import build_database
from .snapshot import ist_minute, open_store

ROOT = Path(__file__).resolve().parents[1]
START = "x29e267e6f08b"


class ChatServer(ThreadingHTTPServer):
    def __init__(self, path, port):
        self.path = path
        self.sessions = OrderedDict()
        self.lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def ask(self, token, prompt):
        with self.lock, open_store(self.path) as db:
            question, last, previous = self.sessions.get(token, (START, "summary", None))
            if token and token not in self.sessions:
                return 409, {"error": "Session expired. Reset the chat to start again."}
            chat = Conversation(db, question)
            chat.last, chat.previous = last, previous
            answer = chat.ask(prompt)
            if answer == HELP:
                answer = HELP.splitlines()[0]
            at = db.execute("SELECT at FROM questions WHERE id=?", (chat.question,)).fetchone()[0]
            token = token or secrets.token_urlsafe()
            self.sessions[token] = chat.question, chat.last, chat.previous
            self.sessions.move_to_end(token)
            if len(self.sessions) > 64:
                self.sessions.popitem(last=False)
            return 200, dict(session=token, answer=answer, at=ist_minute(at), question=chat.question)


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def reply(self, status, data, mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.reply(200, Path(__file__).with_name("chat.html").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/ask":
            return self.send_error(404)
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host:
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384 or self.headers.get_content_type() != "application/json":
                raise ValueError
            data = json.loads(self.rfile.read(size))
            prompt, token = data["prompt"], data.get("session", "")
            if not isinstance(token, str) or not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 1000:
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            return self.reply(400, {"error": "Enter a question of up to 1,000 characters."})
        self.reply(*self.server.ask(token, prompt.strip()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="Open the chat in your browser")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "chat.db"
        build_database(ROOT / "data/1000/renewal", path)
        with ChatServer(path, args.port) as server:
            url = f"http://127.0.0.1:{server.server_port}"
            print(f"Open {url}   (Ctrl+C to stop)", flush=True)
            if args.open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
