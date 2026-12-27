"""Run one campaign through the graph, including the human resume step."""
import datetime as dt
import uuid

from langgraph.types import Command

from app.graph import build_graph, load_data
from app.llm import LLM
from app.rag import FAQ


def run_campaign(store, llm=None, only=None, phone_factory=None, reviewer=None, keep_optouts=False) -> dict:
    llm = llm or LLM()
    data = load_data()
    date = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    store.seed(data, date, keep_optouts)
    graph = build_graph(llm, FAQ(llm), store, data, phone_factory)
    run_id = uuid.uuid4().hex[:8]
    queue = [only] if only else [v["id"] for v in data["visits"]]
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 100, "run_name": "repair-visit-campaign",
              "tags": [f"case:{only or 'all'}"], "metadata": {"run_id": run_id, "model": llm.label}}
    state = graph.invoke({"run_id": run_id, "date": date, "queue": queue,
                          "holds": {v["id"]: v["slot"] for v in data["visits"]}}, config)
    if "__interrupt__" in state:
        pending = state["__interrupt__"][0].value
        notes = reviewer(pending) if reviewer else {}
        # LangGraph ignores an empty dict as a resume value, so the notes are always wrapped
        state = graph.invoke(Command(resume={"notes": notes}), config)
        assert "__interrupt__" not in state, "graph did not resume"
    state["data"] = data
    return state
