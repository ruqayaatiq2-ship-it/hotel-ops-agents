"""Verify the live demo from the same environment as the Python app."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from storage import SupabaseStore

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def call(base, path, data=None, staff_key=None):
    headers = {"Content-Type": "application/json"}
    if staff_key:
        headers["Authorization"] = "Bearer " + staff_key
    request = Request(base + path, data=json.dumps(data).encode() if data else None,
                      headers=headers)
    try:
        with urlopen(request, timeout=40) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"{path} returned HTTP {error.code}") from None
    except URLError:
        raise RuntimeError(f"Could not reach {path}. Confirm the live app is running.") from None

def main():
    required = ("STAFF_KEY", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")
    missing = [name for name in required if not os.getenv(name)]
    require(not missing, "Set " + ", ".join(missing))
    base = "http://127.0.0.1:" + os.getenv("PORT", "8000")
    staff = os.environ["STAFF_KEY"]
    store = SupabaseStore(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    _, health = call(base, "/health")
    require(health["intake"] == "n8n", "Start the app with the published n8n webhook URL.")
    event_id = "smoke-" + uuid4().hex
    data = {"event_id": event_id,
            "message": "The AC in room 204 stopped working. I would like a refund."}
    status, result = call(base, "/guest", data)
    require(status == 201 and not result["duplicate"], "Expected a new ticket through n8n.")
    require(result["work_order_queued"] and result["staff_review_needed"],
            "Expected a work order and pending review. Inspect the ticket for model fallback.")
    require(any(item["source"] == "H-02" for item in result["replies"]), "Missing refund policy H-02.")
    ticket = store.get(event_id)
    require(ticket and ticket["ticket_id"] == result["ticket_id"], "Matching Supabase row was not found.")
    intake = next((item for item in ticket["history"] if item["agent"] == "intake"), {})
    model_provider = "Gemini" if os.getenv("GEMINI_API_KEY") else "OpenAI"
    require(intake.get("outcome") == "classified" and (intake.get("tokens") or 0) > 0,
            f"The ticket does not show a successful {model_provider} call with token usage.")
    require(ticket["work_order"]["room"] == "204", "Unexpected maintenance room.")
    print(f"PASS n8n → Python/{model_provider} → Supabase. Ticket {ticket['ticket_id']}, {intake['tokens']} tokens.")
    _, queue = call(base, "/staff", staff_key=staff)
    require(any(row["event_id"] == event_id for row in queue["tickets"]), "Ticket missing from staff queue.")
    _, decision = call(base, "/staff/decision", {"event_id": event_id, "decision": "rejected",
                         "note": "Fictional integration smoke test."}, staff)
    require(decision["ticket"]["review_status"] == "rejected", "Staff decision did not persist.")
    status, retry = call(base, "/guest", data)
    final_ticket = store.get(event_id)
    require(status == 200 and retry["duplicate"] and retry["ticket_id"] == ticket["ticket_id"],
            "The retry did not return the existing ticket.")
    require(final_ticket["work_order"] == ticket["work_order"]
            and final_ticket["review_status"] == "rejected", "Retry changed stored state.")
    print("PASS staff rejection persisted and retry reused the ticket and work order.")

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, HTTPError, URLError) as error:
        message = (str(error) if isinstance(error, RuntimeError) else
                   "Direct Supabase check failed. Verify the project URL, key, and migration.")
        raise SystemExit(message) from None

