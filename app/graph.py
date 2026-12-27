"""LangGraph: calling -> detail -> (next visit) -> decision -> human handoff -> save."""
import json
import operator
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import calling, decision, detail
from app.config import SLOTS
from app.telephony import ScriptedPhone

DATA = Path(__file__).resolve().parent.parent / "data" / "mock_data.json"


def load_data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


class State(TypedDict, total=False):
    run_id: str
    date: str
    queue: list[str]                 # visit ids still to call
    current: dict                    # the visit being handled
    holds: dict[str, str]            # visit id -> slot it occupies right now
    cases: Annotated[list, operator.add]
    responses: Annotated[list, operator.add]
    transcripts: Annotated[list, operator.add]
    decisions: list
    schedule: list


def build_graph(llm, faq, store, data: dict, phone_factory=None):
    """Dependencies are closed over, so the state stays plain serialisable data."""
    visits = {v["id"]: v for v in data["visits"]}
    scripts = {x["id"]: x["script"] for x in data["visits"] + data["waiting_list"]}
    techs = [t["id"] for t in data["technicians"]]
    phones: dict = {}

    def phone_for(ref):
        if ref not in phones:
            phones[ref] = (phone_factory and phone_factory(ref)) or ScriptedPhone(scripts[ref])
        return phones[ref]

    def calling_agent(state):
        visit = visits[state["queue"][0]]
        if visit["customer_id"] in store.opt_outs():
            outcome, log = "do_not_call", [{"ref": visit["id"], "attempt": 0, "key": None, "outcome": "skipped_opt_out"}]
        else:
            outcome, log = calling.call(phone_for(visit["id"]), visit["id"])
        return {"current": {"visit": visit, "outcome": outcome, "info": None}, "responses": log}

    def detail_agent(state):
        case = state["current"]
        booked = case["visit"]["slot"]
        others = [s for ref, s in state["holds"].items() if ref != case["visit"]["id"]]
        free = [s for s in SLOTS if others.count(s) < len(techs)]
        info = detail.collect(phone_for(case["visit"]["id"]), llm, faq, booked, free)
        return {"current": {**case, "info": info}}

    def record_case(state):
        case = state["current"]
        ref = case["visit"]["id"]
        result = decision.decide(case)
        holds = {k: v for k, v in state["holds"].items() if k != ref}
        if result["slot"]:
            holds[ref] = result["slot"]
        return {"cases": [case], "holds": holds, "queue": state["queue"][1:],
                "transcripts": [{"ref": ref, "turns": phone_for(ref).transcript}]}

    def decision_agent(state):
        rows = [decision.decide(c) for c in state["cases"]]
        schedule = decision.assign_technicians(rows, techs)
        freed = [c["visit"]["slot"] for c, d in zip(state["cases"], rows) if d["slot"] != c["visit"]["slot"]]
        opted = store.opt_outs()
        waiting = [{**w, "do_not_call": w["customer_id"] in opted} for w in data["waiting_list"]]
        schedule, extra, responses, transcripts = decision.fill_from_waitlist(
            schedule, freed, waiting, techs, phone_for)
        for row in list(schedule):
            if not store.book(row, state["date"]):
                schedule.remove(row)
                for d in rows + extra:
                    if d["ref"] == row["ref"]:
                        d.update(status="released", slot=None, needs_human=True,
                                 reason="Slot already booked in the database: human to rebook.")
        return {"decisions": rows + extra, "schedule": schedule,
                "responses": responses, "transcripts": transcripts}

    def human_handoff(state):
        queue = sorted((d for d in state["decisions"] if d["needs_human"]),
                       key=lambda d: d["priority"] != "urgent")
        # Pauses the graph here until a person resumes it with {ref: note}.
        notes = interrupt([{k: d[k] for k in ("ref", "priority", "reason")} for d in queue])["notes"]
        return {"decisions": [{**d, "human_note": notes.get(d["ref"])} if d["needs_human"] else d
                              for d in state["decisions"]]}

    def save(state):
        stamp = {"run_id": state["run_id"]}
        opted = [c["visit"]["customer_id"] for c in state["cases"]
                 if c["outcome"] == "do_not_call" or "do_not_call" in (c["info"] or {}).get("flags", [])]
        waiting = {w["id"]: w["customer_id"] for w in data["waiting_list"]}
        opted += [waiting[r["ref"]] for r in state["responses"]
                  if r["outcome"] == "do_not_call" and r["ref"] in waiting]
        store.save_results(state["run_id"], state["date"], state["responses"], state["decisions"], opted)
        store.save_docs("transcripts", [{**stamp, **t} for t in state["transcripts"]])
        store.save_docs("extractions", [{**stamp, "ref": c["visit"]["id"], **e}
                                        for c in state["cases"] for e in (c["info"] or {}).get("extractions", [])])
        store.save_docs("decision_logs", [{**stamp, **d} for d in state["decisions"]])
        return {}

    g = StateGraph(State)
    for name, node in [("calling_agent", calling_agent), ("detail_agent", detail_agent), ("record_case", record_case),
                       ("decision_agent", decision_agent), ("human_handoff", human_handoff), ("save", save)]:
        g.add_node(name, node)
    g.add_edge(START, "calling_agent")
    g.add_conditional_edges("calling_agent",
                            lambda s: "detail_agent" if s["current"]["outcome"] in ("confirmed", "reschedule") else "record_case",
                            ["detail_agent", "record_case"])
    g.add_edge("detail_agent", "record_case")
    g.add_conditional_edges("record_case", lambda s: "calling_agent" if s["queue"] else "decision_agent",
                            ["calling_agent", "decision_agent"])
    g.add_conditional_edges("decision_agent",
                            lambda s: "human_handoff" if any(d["needs_human"] for d in s["decisions"]) else "save",
                            ["human_handoff", "save"])
    g.add_edge("human_handoff", "save")
    g.add_edge("save", END)
    return g.compile(checkpointer=MemorySaver())
