# Harbor House · Hotel Ops Agents

A runnable portfolio demo for a fictional hotel. A guest request can produce a policy reply, queue a maintenance work order and enter staff review under a single ticket ID.

[Watch the three-minute walkthrough](https://github.com/ruqayaatiq2-ship-it/hotel-ops-agents/blob/main/hotel-ops-walkthrough.mp4) · [See the test results](DEMO.md)

## Run locally

Use Python 3.10+ from the repository folder. The app uses the standard library and creates a SQLite database automatically.

```powershell
$env:STAFF_KEY = "demo-staff"
$env:INGEST_KEY = "demo-intake"
python app.py
```

Open http://127.0.0.1:8000. Enter “The AC in room 204 stopped working. I’d like a refund.” Send it, load the staff queue with `demo-staff`, and approve or reject the case. Select **Resend last request** to reuse the same event ID. The same ticket and one queued work order should appear. Use only fictional data and keep the demo bound to localhost.

```powershell
python -m unittest -v
```

## Configure the integrations

1. **Supabase.** Run [the SQL migration](supabase/migrations/001_tickets.sql) in the project SQL editor. Set `SUPABASE_URL` to the project base URL and `SUPABASE_SERVICE_ROLE_KEY` to its backend secret key or legacy service-role JWT in the Python server environment. Restart Python. The key stays server-side. Submit a fresh request and inspect the `tickets` table.
2. **n8n.** Import [the workflow export](n8n/hotel-intake.json). Set **Guest webhook** Header Auth to `X-Hotel-Webhook-Key` with a new secret. Set **Python intake** Header Auth to `Authorization: Bearer <INGEST_KEY>` and ensure its request URL reaches the Python service. The default URL assumes n8n and Python run on the same host outside a container. Publish the workflow and set the Python process's `N8N_WEBHOOK_URL` to its production webhook URL and `N8N_WEBHOOK_KEY` to the new secret. Restart Python and submit a guest request. Check that the n8n execution completed, the guest saw the ticket ID, and the same ID appears in Supabase.
3. **Gemini intake.** Set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` in the server environment. The model has a free tier subject to project eligibility and quota. Alternatively, use `OPENAI_API_KEY` and `OPENAI_MODEL` with a compatible Chat Completions model. Gemini takes precedence when configured. Keep both providers' settings unset for the rule-based demo.

With the app running and the same environment settings available in a second terminal, run `python smoke_live.py` to verify a real model call, Supabase persistence, staff rejection and duplicate delivery through n8n.

## How the workflow works

- The web form posts to `/guest`. Python forwards it to n8n when configured. n8n calls the authenticated `POST /requests` intake endpoint and returns the result.
- Intake emits structured routes. The guest support handler retrieves a matching policy under a stable source ID. The maintenance handler proposes a work order only when the room number is stated in the message. These handlers run deterministically. The optional LLM is used for intake classification.
- Python validates model output, enforces staff review for refunds, and forwards missing information, missing policies or model failures for review. Staff decisions record a status, optional note and timestamp. Approval records a decision in the demo without initiating a payment.
- A unique event ID deduplicates writes. The work order lives in the same atomic ticket row. Concurrent deliveries can repeat model inference but can only commit one ticket and one work order. Concurrent reviewers can complete a pending case only once.
- Each ticket stores agent outcomes, elapsed time and any token usage returned by the provider. The demo limits guest message length, model output tokens, and provider request time. The staff key is a shared demo credential.

See [test results and demo walkthrough](DEMO.md). The 17 local tests passed, and a separate end-to-end run on December 22, 2026 passed with live n8n, Gemini and Supabase.

