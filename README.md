# Voice Repair Agent

A mock **Voice AI agent system** that confirms home-appliance repair visits, collects customer details in English, Hindi, or Hinglish, answers supported questions from an FAQ, and prepares a technician schedule for the next day.

The project simulates a repair service with **10 booked visits, 3 technicians, and 4 waiting-list customers**. It uses mock customer data and a text-based phone interface; no real customers are called.

> **Assignment scope:** This is a two-day prototype. The telephony layer is simulated, while the agent workflow, decision rules, database persistence, RAG flow, and integration design are implemented as described below.

---

## Contents

- [Problem and goals](#problem-and-goals)
- [Features](#features)
- [Architecture](#architecture)
- [Agent workflow](#agent-workflow)
- [Technology stack](#technology-stack)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Setup](#setup)
- [Configuration](#configuration)
- [Run the project](#run-the-project)
- [Test scenarios](#test-scenarios)
- [Scheduling and decision rules](#scheduling-and-decision-rules)
- [Database design](#database-design)
- [RAG and FAQ handling](#rag-and-faq-handling)
- [LangSmith tracing](#langsmith-tracing)
- [Tests and verification](#tests-and-verification)
- [Integration design](#integration-design)
- [Known limitations and future improvements](#known-limitations-and-future-improvements)
- [Demo walkthrough](#demo-walkthrough)
- [Assignment requirement mapping](#assignment-requirement-mapping)

---

## Problem and goals

A home-appliance repair service has visits scheduled for tomorrow. Before dispatching technicians, the service needs to confirm that customers will be home and ready for the appointment.

The system is designed to:

1. Contact each customer using a simulated phone interaction.
2. Record confirmations, cancellations, rescheduling requests, invalid input, and unanswered calls.
3. Collect the appliance problem, a nearby address landmark, and the preferred time slot.
4. Interpret English, Hindi, and Hinglish replies and convert them into structured data.
5. Answer customer questions using a small FAQ and price-list knowledge base.
6. Escalate urgent, unclear, and unsupported cases to a human.
7. Assign available technicians and offer released slots to waiting-list customers.
8. Persist structured operational data and conversation records separately.

All names, phone numbers, visits, and customer interactions are mock data stored in `data/mock_data.json`.

## Features

- **Three-agent workflow:** Calling, Detail, and Decision agents connected through LangGraph.
- **Conditional routing:** Routes confirmed, cancelled, rescheduled, unclear, urgent, and opt-out cases appropriately.
- **Customer detail extraction:** Uses a Pydantic schema for appliance problem, landmark, preferred slot, language, and safety/customer-intent flags.
- **English, Hindi, and Hinglish support:** LLM-based extraction when configured, with a deliberately limited rule-based fallback.
- **FAQ retrieval:** BM25 retrieval over `data/faq.md`; unsupported questions are passed to a human instead of being answered with invented information.
- **Safety escalation:** Deterministic keyword checks supplement model extraction for safety and do-not-call phrases.
- **Human handoff:** LangGraph `interrupt()` pauses the workflow for cases requiring review.
- **Waiting-list handling:** Released slots are offered in priority order; a slot is assigned only after acceptance.
- **Booking protection:** PostgreSQL unique constraints prevent duplicate technician-slot and customer-day bookings.
- **Conversation audit trail:** Transcripts, extracted fields, and decision logs are stored in MongoDB.
- **Speech-input option:** In interactive mode, a local WAV file can be transcribed through the configured Whisper-compatible endpoint.
- **Observability:** LangSmith tracing can capture successful and failed runs.

## Architecture

```mermaid
flowchart TD
  S([Start]) --> C[Calling agent]
  C -->|1 confirm / 3 reschedule| D[Detail agent]
  C -->|2 cancel, no answer, bad key, opt out| R[Record case]
  D <-->|customer question| F[FAQ RAG]
  D --> R
  R -->|more visits| C
  R -->|queue empty| X[Decision agent: schedule + waiting list]
  X -->|urgent or unclear| H{{Human handoff: interrupt}}
  X -->|nothing to review| P[Save]
  H --> P --> E([End])
```

### Agent responsibilities

| Agent | Responsibility | Main implementation |
|---|---|---|
| Calling Agent | Simulates dialing, reads the IVR choice, responds to the customer, and records every attempt/input | `app/agents/calling.py` |
| Detail Agent | Collects the appliance problem, landmark, and preferred slot; handles questions, ambiguity, safety reports, and opt-outs | `app/agents/detail.py` |
| Decision Agent | Applies explicit business rules, assigns technicians, and fills released slots from the waiting list | `app/agents/decision.py` |

The Decision Agent uses deterministic rules rather than asking an LLM to make scheduling decisions. This keeps booking decisions repeatable and explainable.

## Technology stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Application runtime |
| LangGraph | Stateful agent orchestration, conditional routing, checkpointing, and human interruption |
| LangChain | Prompt templates, model calls, and structured output |
| Pydantic | Validated extraction and FAQ-answer schemas |
| Groq-compatible API | LLM endpoint configured through the OpenAI-compatible LangChain client |
| BM25 (`rank-bm25` / LangChain retriever) | FAQ retrieval |
| PostgreSQL | Structured operational records and booking constraints |
| MongoDB | Transcripts, extracted JSON, and decision logs |
| LangSmith | Run tracing and debugging |
| Whisper-compatible endpoint | Optional speech-to-text for interactive WAV input |
| pytest | Automated tests |

## Project structure

```text
voice-repair-agent/
├── app/
│   ├── agents/
│   │   ├── calling.py          # IVR, retries, and call-response logging
│   │   ├── detail.py            # Detail collection and customer follow-up
│   │   └── decision.py          # Scheduling and waiting-list rules
│   ├── campaign.py              # Runs and resumes a campaign
│   ├── config.py                # Environment configuration
│   ├── db.py                    # PostgreSQL, MongoDB, and in-memory stores
│   ├── extract.py               # LLM extraction and rule-based fallback
│   ├── graph.py                 # LangGraph state and routing
│   ├── llm.py                   # LangChain prompts and model setup
│   ├── rag.py                   # FAQ retrieval and grounded answers
│   ├── schemas.py               # Pydantic data contracts
│   └── telephony.py             # Scripted and interactive phone simulation
├── data/
│   ├── faq.md                   # FAQ and price-list knowledge base
│   └── mock_data.json           # Mock customers, visits, technicians, and waitlist
├── db/
│   ├── schema.sql               # PostgreSQL schema and constraints
│   ├── queries.sql              # PostgreSQL demonstration query
│   └── queries.js               # MongoDB demonstration queries
├── docs/
│   ├── DEMO_SCRIPT.md           # Suggested three-minute demo
│   ├── INTEGRATION.md           # Proposed booking-platform integration
│   └── RESULTS.md               # Results and transcripts for the eight cases
├── finetune/
│   └── samples.jsonl            # Ten sample extraction examples (no training performed)
├── tests/
│   └── test_cases.py            # Automated tests
├── docker-compose.yml            # Local PostgreSQL and MongoDB services
├── main.py                       # Application entry point
├── run_cases.py                  # Generates the eight-case results report
├── requirements.txt
├── pytest.ini
├── .env.example
└── README.md
```

## Requirements

- Python **3.12**
- PostgreSQL and MongoDB if running with database persistence
- An LLM API key for model-based extraction and FAQ answering
- A LangSmith API key for remote tracing (optional)
- Docker Desktop / Docker Engine if using the provided Compose setup

The application can also run in rules-only mode without an LLM API key. The rule-based parser is intentionally limited and should not be treated as equivalent to model-based multilingual extraction.

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/VedantRajekar/voice-repair-agent.git
cd voice-repair-agent
```

If you received the project as a ZIP, extract it and open a terminal in the `voice-repair-agent` directory.

### 2. Create and activate a virtual environment

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Create your local environment file:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux**

```bash
cp .env.example .env
```

Open `.env` and add the credentials you want to use. See [Configuration](#configuration).

### 5. Start the databases

Without Docker, create free databases on Neon (PostgreSQL) and MongoDB Atlas and put their connection strings in `.env`. To use the local services defined in `docker-compose.yml` instead:

```bash
docker compose up -d
```

This starts PostgreSQL and MongoDB. The application creates the PostgreSQL tables from `db/schema.sql` when it connects.

You can instead use your own PostgreSQL and MongoDB instances by changing the connection strings in `.env`.

> If you only want to try the workflow without databases, use `python main.py --no-db`.

## Configuration

The project reads settings from `.env`.

| Variable | Purpose | Example / default |
|---|---|---|
| `LLM_API_KEY` | API key for the configured LLM endpoint | Required for LLM mode |
| `LLM_MODEL` | Model name | `openai/gpt-oss-120b` |
| `LLM_BASE_URL` | OpenAI-compatible API base URL | `https://api.groq.com/openai/v1` |
| `LANGSMITH_TRACING` | Enables LangSmith tracing | `true` |
| `LANGSMITH_API_KEY` | LangSmith API key | Optional |
| `LANGSMITH_PROJECT` | LangSmith project name | `voice-repair-agent` |
| `POSTGRES_DSN` | PostgreSQL connection string | `postgresql://repair:repair@localhost:5432/repair` |
| `MONGO_URL` | MongoDB connection string | `mongodb://localhost:27017` |
| `MONGO_DB` | MongoDB database name | `repair` |
| `STT_MODEL` | Speech-to-text model used for WAV input | `whisper-large-v3` |

For LangSmith accounts hosted outside the default region, set `LANGSMITH_ENDPOINT` to the endpoint provided by your LangSmith account.

**Security:** Never commit `.env`, API keys, database passwords, audio recordings, or other secrets. The repository should contain `.env.example` with blank credential values only. If a credential has already been committed or shared, revoke/rotate it.

## Run the project

Run commands from the project root with the virtual environment activated.

### Run the full mock campaign

```bash
python main.py
```

Processes the ten scheduled visits, handles the waiting list, and saves results to PostgreSQL and MongoDB.

### Run with interactive human review

```bash
python main.py --review
```

When the graph reaches a human-review interruption, the terminal displays the pending cases and accepts a review note.

### Interact as a customer

```bash
python main.py --only V07 --live V07
```

The selected visit is handled through the interactive console. You can answer the simulated call, enter the keypad choice, and type customer replies.

For speech input, enter a WAV file path prefixed with `@` when prompted:

```text
@audio/reply.wav
```

The audio is transcribed through the configured Whisper-compatible endpoint. This is speech input to a text simulation, not a live telephone call.

### Run without database services

```bash
python main.py --no-db
```

Uses the in-memory store. This is useful for a quick local demonstration and does not persist records after the process exits.

### Run a deliberate failed LLM trace

```bash
python main.py --fail-demo
```

This intentionally configures a nonexistent model to demonstrate an error trace in LangSmith. Use only for the failure demonstration.

### Run a single scripted visit

```bash
python main.py --only V07
```

### Preserve opt-out flags between database demo runs

```bash
python main.py --keep-optouts
```

This prevents the demo seeding step from clearing existing customer do-not-call flags.

### Generate the eight-case results report

```bash
python run_cases.py
```

This runs the scripted scenarios in memory and regenerates `docs/RESULTS.md`.

## Test scenarios

The assignment specifies eight customer behaviours. The project includes scripted mock interactions and documents the resulting decisions in [`docs/RESULTS.md`](docs/RESULTS.md).

| # | Customer behaviour | Expected system behaviour |
|---:|---|---|
| 1 | Customer presses `7` | Records invalid input, retries the menu, and escalates if no valid key is received within the retry limit |
| 2 | Customer does not answer | Records unanswered attempts and holds the visit for human follow-up |
| 3 | Customer confirms, then says they will not be home | Asks whether to cancel or choose another time; releases the slot if cancellation is selected |
| 4 | Customer says, “Come sometime after lunch, maybe” | Requests clarification; holds the slot for human review if the time remains unclear |
| 5 | Customer requests a slot that is already full | Offers available alternatives and books only a slot the customer accepts |
| 6 | Customer reports a burning smell | Gives a safety-oriented response and marks the case urgent for human follow-up |
| 7 | Customer asks for a repair cost not present in the FAQ | Does not invent a price; records the unanswered question and routes it to a human |
| 8 | Customer says, “Do not call me again” | Records the opt-out and prevents future calls when the persisted opt-out is retained |

### Sample structured extraction

Customer reply:

```text
Fridge is not cooling, near SBI ATM, 2 to 4.
```

Illustrative structured result:

```json
{
  "problem": "Fridge is not cooling",
  "landmark": "near SBI ATM",
  "slot": "14-16",
  "slot_certainty": "clear",
  "day": "tomorrow",
  "not_home": false,
  "cancel": false,
  "do_not_call": false,
  "urgent": false,
  "question": null,
  "language": "en"
}
```

The actual extraction is validated against the Pydantic model in `app/schemas.py`. The model may return `null` for fields the customer has not supplied; the agent should ask follow-up questions rather than inventing missing details.

## Scheduling and decision rules

The Decision Agent uses explicit rules and returns a one-line reason for each decision.

| Situation | Scheduling outcome | Human follow-up |
|---|---|---|
| Confirmed with required details | Confirmed | No |
| Burning smell or another detected safety risk | Held; do not dispatch until reviewed | Urgent |
| No answer after two attempts | Held | Yes |
| No valid keypad choice after three attempts | Held | Yes |
| Time/details remain unclear | Held | Yes |
| Customer opts out of calls | Held; verify through another channel | Yes |
| Customer cancels | Slot released | No |
| Customer is unavailable and gives no replacement time | Slot released | Yes |
| Requested slot is full | Alternatives offered; book only after acceptance | If unresolved |
| Question is not answered by the FAQ | Booking decision remains separate from the question | Yes, for the question |

**Meaning of `held`:** The slot remains reserved in the schedule, but the technician must not be dispatched until a human confirms the next action. This avoids sending a technician to an unready home or silently reallocating a customer's booking.

The waiting-list flow considers customers by priority and preferred slots. A waiting-list customer is booked only after accepting an offered slot.

## Database design

The project uses PostgreSQL and MongoDB for different data-access needs.

### PostgreSQL — operational system of record

Stores structured records:

- Customers and do-not-call flags
- Visits and visit status
- Technicians
- Waiting-list entries
- Keypad/call responses
- Final technician schedule

The schema is in [`db/schema.sql`](db/schema.sql).

**Double-booking protection**

The schedule table defines:

- `UNIQUE (technician_id, visit_date, slot)` — one job per technician in a time slot.
- `UNIQUE (customer_id, visit_date)` — one booking per customer per day.

Bookings use `INSERT ... ON CONFLICT DO NOTHING`, so the database rejects conflicting inserts instead of relying only on application-level checks.

Run the PostgreSQL demonstration query from `db/queries.sql` to list tomorrow's schedule by technician.

### MongoDB — conversation and agent records

Stores document-shaped records:

- `transcripts`
- `extractions`
- `decision_logs`

These records contain nested turns, extracted fields, and decision metadata. Their shape is more flexible than the relational booking records.

Use [`db/queries.js`](db/queries.js) to inspect a saved document and find cases sent to a human.

### In-memory store

`MemoryStore` in `app/db.py` is used for scripted tests and the `--no-db` mode. It is not persistent and should not be treated as a production database.

## RAG and FAQ handling

The knowledge base is maintained in [`data/faq.md`](data/faq.md).

The RAG flow in `app/rag.py`:

1. Splits the FAQ into sections.
2. Builds a BM25 retriever over section titles, match phrases, and content.
3. Retrieves the most relevant sections for a customer question.
4. When an LLM is configured, asks it to answer using the retrieved context and return a structured answer with a source.
5. Accepts the answer only when the model marks it answerable and cites a retrieved section.
6. If the answer is not supported, returns a fallback message and marks the question for human follow-up.

BM25 was selected because the supplied knowledge base is short. It provides a lightweight lexical retrieval baseline without requiring an embedding model or vector database.

The FAQ is intentionally small. If a customer asks for information not present in it—for example, a repair price that depends on inspection—the system should say it does not have that information and pass the question to a human.

## LangSmith tracing

LangSmith tracing is configured through environment variables in `.env`.

The campaign sets a run name, tags, and metadata so runs can be identified by scenario or campaign. The FAQ retrieval function is also traceable.

One successful run and one deliberately failed run:

- Successful trace: [Open successful LangSmith trace](https://aws.smith.langchain.com/public/61b917c1-1506-4871-9e60-9ca771bdaecd/r/01a2b6e1-7f5a-7184-8080-f8211acad5af?start_time=2026-12-27T09%3A42%3A41.241278Z)
- Failed trace: [Open failed LangSmith trace](https://aws.smith.langchain.com/public/2f7cd833-c7b9-4d21-9833-7cb8500a5c8e/r/01a2b6e5-5d18-71ef-9dea-e0ca481b14aa?start_time=2026-12-27T09%3A46%3A54.6166Z)

Do not publish traces containing real customer information or credentials. The supplied demo uses mock data.

## Tests and verification

Run the automated test suite:

```bash
pytest
```

The database concurrency test is skipped by default. To include it, configure the test database and set:

**Windows PowerShell**

```powershell
$env:RUN_DB_TESTS = "1"
pytest
```

**macOS / Linux**

```bash
RUN_DB_TESTS=1 pytest
```

Generate the documented test-case transcripts and decisions:

```bash
python run_cases.py
```

Results so far:

| Check | Status |
|---|---|
| Automated tests in rules mode | 13 passed, 1 database test skipped by default |
| Eight test cases with `openai/gpt-oss-120b` | Same outcomes as rules mode |
| Full run on Neon (PostgreSQL) and MongoDB Atlas | Working |
| Booking race test | Passed on local databases during development |
| LangSmith tracing and Whisper speech input | Working |
| Docker Compose | Not yet tested (Neon and Atlas were used instead) |

The database test clears tomorrow's schedule, so run `python main.py` again after it.

## Integration design

The proposed integration with an existing booking platform is documented in [`docs/INTEGRATION.md`](docs/INTEGRATION.md).

It covers:

- Loading next-day visits, technicians, and waiting-list entries through APIs.
- Receiving booking-platform events through webhooks.
- Connecting a production telephony provider such as Twilio or Exotel.
- Receiving call status, keypad, and recording callbacks.
- Resuming human handoffs.
- Writing schedule updates back through an idempotent API.
- Handling duplicate webhooks, provider outages, worker failures, booking conflicts, and safety escalations.
- Using an outbox and persistent checkpointer in a production deployment.

**Important:** This document is a proposed integration design. The current project uses a scripted/interactive console phone simulator and does not place real calls or connect to a live booking platform.

## Known limitations and future improvements

This prototype deliberately keeps the scope small. The main limitations are:

1. **No live telephony:** `app/telephony.py` provides scripted and console simulations. A Twilio or Exotel adapter is not implemented.
2. **In-memory graph checkpointing:** The current graph uses `MemorySaver`. A paused handoff does not survive an application restart. A persistent PostgreSQL-backed checkpointer is proposed for production.
3. **Limited rule-based fallback:** The offline parser is scenario-focused and will not reliably understand every English, Hindi, or Hinglish expression.
4. **Safety keyword coverage:** Deterministic safety checks supplement the LLM but cannot detect every possible description of a hazard. Production use needs broader testing and a carefully designed escalation policy.
5. **Human review is simulated:** The prototype collects review notes in the terminal. It does not include a staff dashboard or a full workflow for changing and reconciling bookings after review.
6. **BM25 retrieval:** Lexical retrieval may miss paraphrases and some Hindi/Hinglish questions. A multilingual embedding-based retriever could be evaluated if the knowledge base grows.
7. **No production deployment:** Authentication, authorization, secrets management, monitoring/alerting, retention policies, and deployment infrastructure need to be added before real customer use.

## Demo walkthrough

A suggested three-minute recording plan is available in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

A concise demonstration can show:

1. The architecture and three agent roles.
2. An urgent safety case using `V07`.
3. An invalid keypad input and a Hindi/Hinglish response.
4. The human-review interruption using `--review`.
5. The PostgreSQL technician schedule and a MongoDB human-review query.
6. The successful and failed LangSmith traces.

Use mock data only. Do not call phone numbers unless the owner has explicitly agreed.

## Assignment requirement mapping

| Assignment requirement | Where it is addressed |
|---|---|
| Calling agent and keypad responses | `app/agents/calling.py`, `app/telephony.py` |
| Record every response, including no answer and wrong key | `app/agents/calling.py`, PostgreSQL `call_responses` |
| Detail collection and structured JSON | `app/agents/detail.py`, `app/extract.py`, `app/schemas.py` |
| Hindi and English / Hinglish handling | `app/llm.py`, `app/extract.py`, optional Whisper input in `app/telephony.py` |
| Decision agent and technician scheduling | `app/agents/decision.py` |
| Waiting-list slot filling | `app/agents/decision.py` |
| Human handoff | `app/graph.py`, `app/campaign.py` |
| LangGraph state and conditional routing | `app/graph.py` |
| LangChain model calls and structured output | `app/llm.py` |
| RAG over FAQ and price list | `app/rag.py`, `data/faq.md` |
| PostgreSQL schema and schedule query | `db/schema.sql`, `db/queries.sql` |
| MongoDB saved document and human-case query | `app/db.py`, `db/queries.js` |
| Explain database separation | [Database design](#database-design) |
| Prevent double booking | PostgreSQL unique constraints in `db/schema.sql` |
| Eight required test cases | `docs/RESULTS.md`, `run_cases.py` |
| Ten JSONL examples | `finetune/samples.jsonl` |
| Integration design | `docs/INTEGRATION.md` |
| Successful and failed LangSmith traces | [LangSmith tracing](#langsmith-tracing) |

---

## Notes

- No model fine-tuning is performed. `finetune/samples.jsonl` contains the ten requested sample input/output examples only.
- The project is an assignment prototype and is not intended for unsupervised real-world dispatch.
- All scheduling, safety, and opt-out decisions should be reviewed and expanded before production use.