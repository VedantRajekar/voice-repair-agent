# Integration design: plugging into an existing booking platform

```mermaid
flowchart LR
  BP[Booking platform] -->|"1. GET /visits?date=tomorrow (18:00 job)"| API[Agent service]
  BP -->|"webhook visit.created / cancelled"| API
  API --> Q[[Call queue]] --> W[LangGraph workers]
  W -->|"2. place call"| TEL[Twilio / Exotel]
  TEL -->|"3. webhooks: status, keypress, recording"| API
  W --> STT[Speech to text] & LLM[LLM + FAQ RAG]
  W --> PG[(PostgreSQL)]
  W --> MG[(MongoDB)]
  W -->|interrupt| HQ[Human review screen] -->|"POST /handoffs/{id}/resolve"| W
  PG --> OB[[Outbox]] -->|"4. PATCH /visits/{id}"| BP
```

| Interface | Direction | Purpose |
|---|---|---|
| `GET /visits?date=`, `GET /technicians`, `GET /waitlist` | platform → agent | Load the day |
| `PATCH /visits/{id}` `{status, slot, technician_id, reason}` | agent → platform | Write result (with `Idempotency-Key`) |
| `POST /webhooks/platform` | platform → agent | `visit.created`, `visit.cancelled` |
| `POST /webhooks/call-status`, `/webhooks/dtmf`, `/webhooks/recording` | telephony → agent | Answered, busy, key, audio |
| `POST /handoffs/{id}/resolve` | staff → agent | Resume the paused graph |

**Tables.** Existing: `customers, visits, technicians, waiting_list, call_responses, schedule` (see `db/schema.sql`). Added for production: `call_jobs(visit_id UNIQUE, state, attempts, next_attempt_at)`, `webhook_events(provider_event_id PRIMARY KEY)`, `outbox(id, payload, sent_at)`, `handoffs(id, thread_id, ref, priority, resolved_by, note)`. MongoDB: `transcripts, extractions, decision_logs`.

| Failure | Handling |
|---|---|
| Call busy or unanswered | Retry with a delay, inside allowed calling hours; then human |
| Duplicate or out-of-order webhook | Verify signature; insert `provider_event_id`; ignore repeats |
| LLM or speech service down | Timeout, retry, then keypad-only flow and human |
| Booking platform down | Outbox retries with backoff; dead-letter and alert after N tries |
| Two workers book one slot | Unique constraint rejects the second; that case goes to a human |
| Worker crashes mid-call | Persistent LangGraph checkpointer (Postgres) resumes; never re-call if the response is saved |
| Customer changed the visit meanwhile | Version check on `PATCH`; on conflict, reload and send to human |
| Safety report | Page on-call staff at once, do not wait for the batch |

**Privacy.** Honour opt-out before every dial, announce recording, mask phone numbers in logs and traces.
