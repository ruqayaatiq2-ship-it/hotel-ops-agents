# Demo and verification

Ran `python -m unittest -v` against the local SQLite app. All 17 cases passed.

## Live integration results — December 22, 2026

The live smoke test passed with n8n, Gemini 3.5 Flash-Lite and Supabase. The guest request returned HTTP 201, queued a maintenance work order, retrieved policy H-02 and entered staff review. Gemini reported 90 total tokens. Staff rejection persisted, and resending the same event returned HTTP 200 with the original ticket and work order. Both live assertions passed.

The three-minute video illustrates the earlier local demonstration.

| Case | Expected behavior | Result |
|---|---|---|
| Checkout question | Reply cites H-01 | Pass |
| Broken AC in room 204 | Queue one work order for room 204 | Pass |
| AC plus refund | Queue work and route refund for review on one ticket | Pass |
| Wi-Fi question | Reply cites H-03 | Pass |
| Maintenance with no room | Flag for staff and leave work order empty | Pass |
| Unknown policy question | Flag for staff | Pass |
| Policy removed | Flag for staff | Pass |
| Simulated model timeout | Record fallback and hand off to staff | Pass |
| Simulated invalid model output | Hand off to staff | Pass |
| Simulated approval bypass | Keep refund pending despite model route | Pass |
| Model invents a room | Leave work order empty | Pass |
| Duplicate delivery | Return the existing ticket | Pass |
| Event ID reused with changed message | Return HTTP 409 | Pass |
| Six concurrent deliveries | Persist one ticket ID | Pass |
| Concurrent staff decisions | Persist one decision and note | Pass |
| Invalid request input | Reject malformed ID, empty text and overlong message | Pass |
| HTTP workflow | Require protected keys, reject refund, preserve deduplication | Pass |

## Three-minute walkthrough

- **0:00–0:30** Introduce Harbor House and show the guest form. Use fictional room 204.
- **0:30–1:15** Send “The AC in room 204 stopped working. I’d like a refund.” Point out the maintenance work order, policy H-02, and pending staff review.
- **1:15–2:00** Open the staff queue. Reject the refund with a short note. Show the pending count drop to zero.
- **2:00–2:30** Select **Resend last request**. Point out the unchanged ticket ID and the existing work order.
- **2:30–3:00** Show the operations test results. Explain that the event ID is the database uniqueness key and Python owns the approval rule.

