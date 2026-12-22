"""Run with Python 3.10+ using only the standard library."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from secrets import compare_digest
from uuid import uuid4
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from agents import classify_locally, classify_with_model, classify_with_gemini, coordinate
from storage import SQLiteStore, SupabaseStore

ROOT = Path(__file__).parent
EVENT_ID = re.compile(r"[a-zA-Z0-9_-]{8,80}")

def now():
    return datetime.now(timezone.utc).isoformat()

def parse_event(data):
    event_id, message = data.get("event_id"), data.get("message")
    if not isinstance(event_id, str) or not EVENT_ID.fullmatch(event_id):
        raise ValueError("Use an event ID of 8–80 letters, digits, hyphens or underscores.")
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 2000:
        raise ValueError("Enter a message of 1–2000 characters.")
    return event_id, message.strip()

def submit(store, data, classifier=classify_locally):
    event_id, message = parse_event(data)
    existing = store.get(event_id)
    if existing is None:
        ticket = {"event_id": event_id, "ticket_id": str(uuid4()), "message": message,
                  "created_at": now(), **coordinate(message, classifier)}
        if store.insert(ticket):
            return 201, {"duplicate": False, "ticket": ticket}
        existing = store.get(event_id)
    if existing["message"] != message:
        return 409, {"error": "This event ID already belongs to another request."}
    return 200, {"duplicate": True, "ticket": existing}

def make_handler(store, staff_key, ingest_key, classifier=classify_locally,
                 n8n_url="", n8n_key=""):
    class Handler(BaseHTTPRequestHandler):
        def send(self, status, value, content_type="application/json"):
            body = json.dumps(value).encode() if content_type == "application/json" else value
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def authorized(self, key):
            header = self.headers.get("Authorization", "")
            return bool(key) and compare_digest(header.encode(), ("Bearer " + key).encode())

        def read_payload(self):
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 12000:
                raise ValueError("Invalid payload size.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            return data

        def do_GET(self):
            try:
                if self.path == "/":
                    self.send(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
                elif self.path == "/staff":
                    if self.authorized(staff_key):
                        self.send(200, {"tickets": store.pending()})
                    else:
                        self.send(401, {"error": "Enter the staff key."})
                elif self.path == "/health":
                    self.send(200, {"status": "ok", "intake": "n8n" if n8n_url else "direct"})
                else:
                    self.send(404, {"error": "Unknown endpoint."})
            except OSError:
                self.send(503, {"error": "Storage is temporarily unavailable."})

        def do_POST(self):
            try:
                if self.path == "/requests" and not self.authorized(ingest_key):
                    return self.send(401, {"error": "An intake key is required."})
                if self.path == "/staff/decision" and not self.authorized(staff_key):
                    return self.send(401, {"error": "Enter the staff key."})
                data = self.read_payload()
                if self.path == "/guest":
                    event_id, message = parse_event(data)
                    if n8n_url:
                        request = Request(n8n_url, data=json.dumps({
                            "event_id": event_id, "message": message}).encode(),
                            headers={"Content-Type": "application/json", "X-Hotel-Webhook-Key": n8n_key})
                        try:
                            with urlopen(request, timeout=30) as response:
                                status, result = response.status, json.load(response)
                        except HTTPError as error:
                            if error.code == 409:
                                return self.send(409, {"error": "Event ID already in use."})
                            raise
                    else:
                        status, result = submit(store, data, classifier)
                    if status >= 400:
                        return self.send(status, result)
                    # Public response omits the staff record and guest's original message.
                    ticket = result["ticket"]
                    return self.send(status, {"ticket_id": ticket["ticket_id"], "replies": ticket["replies"],
                                              "duplicate": result["duplicate"],
                                              "work_order_queued": bool(ticket["work_order"]),
                                              "staff_review_needed": ticket["review_status"] == "pending"})
                if self.path == "/requests":
                    return self.send(*submit(store, data, classifier))
                if self.path == "/staff/decision":
                    event_id, decision, note = data.get("event_id"), data.get("decision"), data.get("note", "")
                    if (not isinstance(event_id, str) or not EVENT_ID.fullmatch(event_id)
                            or decision not in ("approved", "rejected") or not isinstance(note, str)
                            or len(note) > 500):
                        raise ValueError("Supply a valid event ID, decision and optional note.")
                    ticket = store.get(event_id)
                    if not ticket:
                        return self.send(404, {"error": "Ticket not found."})
                    if not store.decide(ticket, decision, note.strip(), now()):
                        return self.send(409, {"error": "This ticket no longer awaits review."})
                    return self.send(200, {"ticket": store.get(event_id)})
                return self.send(404, {"error": "Unknown endpoint."})
            except (ValueError, UnicodeError) as error:
                self.send(400, {"error": str(error)})
            except (OSError, KeyError):
                self.send(503, {"error": "An upstream service is temporarily unavailable."})
    return Handler

def main():
    staff_key = os.environ.get("STAFF_KEY")
    ingest_key = os.environ.get("INGEST_KEY")
    if not staff_key or not ingest_key:
        raise SystemExit("Set STAFF_KEY and INGEST_KEY before running the server.")
    url = os.environ.get("SUPABASE_URL")
    store = (SupabaseStore(url, os.environ["SUPABASE_SERVICE_ROLE_KEY"]) if url
             else SQLiteStore(os.environ.get("SQLITE_PATH", "hotel.sqlite3")))
    gemini_enabled = bool(os.environ.get("GEMINI_MODEL") or os.environ.get("GEMINI_API_KEY"))
    if gemini_enabled and not (os.environ.get("GEMINI_MODEL") and os.environ.get("GEMINI_API_KEY")):
        raise SystemExit("Set both GEMINI_MODEL and GEMINI_API_KEY to enable Gemini intake.")
    model_enabled = bool(os.environ.get("OPENAI_MODEL") or os.environ.get("OPENAI_API_KEY"))
    if not gemini_enabled and model_enabled and not (os.environ.get("OPENAI_MODEL") and os.environ.get("OPENAI_API_KEY")):
        raise SystemExit("Set both OPENAI_MODEL and OPENAI_API_KEY to enable model intake.")
    handler = make_handler(store, staff_key, ingest_key,
                           classify_with_gemini if gemini_enabled else classify_with_model if model_enabled else classify_locally,
                           os.environ.get("N8N_WEBHOOK_URL", ""), os.environ.get("N8N_WEBHOOK_KEY", ""))
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
    with ThreadingHTTPServer((host, port), handler) as server:
        print(f"Hotel Ops ready on http://{host}:{port}", flush=True)
        server.serve_forever()

if __name__ == "__main__":
    main()

