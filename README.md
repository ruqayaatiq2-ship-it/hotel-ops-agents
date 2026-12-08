# Harbor House · Hotel Ops Agents

A runnable portfolio demo for a fictional hotel. A guest request can produce a policy reply, queue a maintenance work order and enter staff review under a single ticket ID.

[Watch the three-minute walkthrough](hotel-ops-walkthrough.mp4) · [See the test results](DEMO.md)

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

1. **Supabase.** Run [the SQL migration](supabase/migrations/001_tickets.sql) in the project SQL editor. Set `SUPABASE_URL` to the project base URL and `SUPABASE_SERVICE_ROLE_KEY` to its legacy service-role JWT in the Python server environment. Restart Python. The key stays server-side. Submit a fresh request and inspect the `tickets` table.
2. **n8n.** Import [the workflow export](n8n/hotel-intake.json). Set **Guest webhook** Header Auth to `X-Hotel-Webhook-Key` with a new secret. Set **Python intake** Header Auth to `Authorization: Bearer <INGEST_KEY>` and ensure its request URL reaches the Python service. The default URL assumes n8n and Python run on the same host outside a container. Publish the workflow and set the Python process's `N8N_WEBHOOK_URL` to its production webhook URL and `N8N_WEBHOOK_KEY` to the new secret. Restart Python and submit a guest request. Check that the n8n execution completed, the guest saw the ticket ID, and the same ID appears in Supabase.
3. **OpenAI intake.** Set `OPENAI_API_KEY` and `OPENAI_MODEL` to a Chat Completions model your account can use that supports structured outputs. Restart the app and submit a guest request. The intake history records total tokens when returned by the provider. Keep these settings unset to run the reproducible rule-based demo.

## How the workflow works

- The web form posts to `/guest`. Python forwards it to n8n when configured. n8n calls the authenticated `POST /requests` intake endpoint and returns the result.
- Intake emits structured routes. The guest support handler retrieves a matching policy under a stable source ID. The maintenance handler proposes a work order only when the room number is stated in the message. These handlers run deterministically. The optional LLM is used for intake classification.
- Python validates model output, enforces staff review for refunds, and forwards missing information, missing policies or model failures for review. Staff decisions record a status, optional note and timestamp. Approval records a decision in the demo without initiating a payment.
- A unique event ID deduplicates writes. The work order lives in the same atomic ticket row. Concurrent deliveries can repeat model inference but can only commit one ticket and one work order. Concurrent reviewers can complete a pending case only once.
- Each ticket stores agent outcomes, elapsed time and any token usage returned by the provider. The demo limits guest message length, model output tokens, and provider request time. The staff key is a shared demo credential.

See [test results and demo walkthrough](DEMO.md). The automated run used SQLite and deterministic or stubbed classifiers. Live n8n, Supabase and OpenAI require service access for end-to-end verification.

