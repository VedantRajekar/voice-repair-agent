# 3 minute demo video

| Time | Show | Say |
|---|---|---|
| 0:00 | README diagram | The problem and the three agents |
| 0:25 | `python main.py --only V07 --live V07` (press 1, report a burning smell) | Safety rule overrides the model |
| 1:00 | `python main.py --only V02 --live V02` (press 7, then 1, answer in Hinglish) | Retry, then structured JSON |
| 1:30 | `python main.py --review` | Schedule, waiting list, human handoff pauses the graph |
| 2:10 | `psql -f db/queries.sql`, then `mongosh ... db/queries.js` | Why two databases |
| 2:40 | LangSmith: one good and one failed trace | What failed and how you would handle it |

# Questions to rehearse for the 20 minute review
- **Why is the decision agent not an LLM?** Scheduling must be repeatable and every choice explainable.
- **Where is the conditional routing?** Three conditional edges in `app/graph.py`.
- **How does the handoff work?** `interrupt()` stops the graph; a checkpointer keeps state; `Command(resume=...)` continues it.
- **How is double booking prevented?** A unique constraint on technician, date and slot, plus `ON CONFLICT DO NOTHING`.
- **Why BM25 and not embeddings?** Seven short entries. Embeddings would help with paraphrases and Hindi.
- **What if the model misses a safety phrase?** Keyword rules run too and can only raise the flag. They are not exhaustive.
