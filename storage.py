"""The ticket and its one work order are persisted in a single atomic row."""
import json
import sqlite3
from contextlib import closing
from urllib.parse import urlencode
from urllib.request import Request, urlopen

class SQLiteStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""create table if not exists tickets (
                event_id text primary key, ticket json not null)""")

    def get(self, event_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("select ticket from tickets where event_id = ?", (event_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def insert(self, ticket):
        with closing(sqlite3.connect(self.path)) as db, db:
            count = db.execute("insert or ignore into tickets values (?, ?)",
                               (ticket["event_id"], json.dumps(ticket))).rowcount
        return count == 1

    def pending(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""select ticket from tickets
                where json_extract(ticket, '$.review_status') = 'pending'
                order by rowid desc limit 100""").fetchall()
        return [json.loads(row[0]) for row in rows]

    def decide(self, ticket, decision, note, reviewed_at):
        with closing(sqlite3.connect(self.path)) as db, db:
            count = db.execute("""update tickets set ticket = json_set(ticket,
                '$.review_status', ?, '$.review_note', ?, '$.reviewed_at', ?)
                where event_id = ? and json_extract(ticket, '$.review_status') = 'pending'""",
                (decision, note, reviewed_at, ticket["event_id"])).rowcount
        return count == 1

class SupabaseStore:
    def __init__(self, url, key):
        self.url = url.rstrip("/") + "/rest/v1/tickets"
        self.key = key

    def query(self, method, filters=None, payload=None, prefer="return=representation"):
        headers = {"apikey": self.key, "Content-Type": "application/json", "Prefer": prefer}
        if not self.key.startswith("sb_secret_"):
            headers["Authorization"] = "Bearer " + self.key
        request = Request(self.url + ("?" + urlencode(filters) if filters else ""),
                          method=method, data=json.dumps(payload).encode() if payload is not None else None,
                          headers=headers)
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    def get(self, event_id):
        rows = self.query("GET", {"event_id": "eq." + event_id})
        return rows[0] if rows else None

    def insert(self, ticket):
        return bool(self.query("POST", {"on_conflict": "event_id"}, ticket,
                               "resolution=ignore-duplicates,return=representation"))

    def pending(self):
        return self.query("GET", {"review_status": "eq.pending", "order": "created_at.desc", "limit": 100})

    def decide(self, ticket, decision, note, reviewed_at):
        return bool(self.query("PATCH", {"event_id": "eq." + ticket["event_id"],
                                         "review_status": "eq.pending"},
                               {"review_status": decision, "review_note": note, "reviewed_at": reviewed_at}))

