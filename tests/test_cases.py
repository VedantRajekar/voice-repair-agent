import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.campaign import run_campaign
from app.db import DatabaseStore, MemoryStore
from app.extract import extract
from app.rag import FAQ
from app.schemas import Extraction


class NoLLM:
    enabled, strict, label = False, False, "rules"


@pytest.fixture(scope="module")
def state():
    return run_campaign(MemoryStore(), llm=NoLLM())


@pytest.fixture(scope="module")
def result(state):
    return {d["ref"]: d for d in state["decisions"]}


def turns(state, ref):
    return " ".join(t["text"] for x in state["transcripts"] if x["ref"] == ref for t in x["turns"])


def test_1_wrong_key_then_recovers(state, result):
    assert [r["outcome"] for r in state["responses"] if r["ref"] == "V02"] == ["wrong_key", "confirmed"]
    assert result["V02"]["status"] == "confirmed"


def test_2_no_answer(state, result):
    assert len([r for r in state["responses"] if r["ref"] == "V03"]) == 2
    assert result["V03"]["status"] == "held" and result["V03"]["needs_human"]


def test_3_not_home_releases_slot(result):
    assert result["V04"]["status"] == "released"


def test_4_vague_time_goes_to_human(state, result):
    assert "Did you mean 2 to 4" in turns(state, "V05")
    assert result["V05"]["status"] == "held" and result["V05"]["needs_human"]


def test_5_full_slot(state, result):
    assert "is full" in turns(state, "V06")
    assert result["V06"]["slot"] == "16-18"


def test_6_burning_smell_is_urgent(state, result):
    assert result["V07"]["priority"] == "urgent" and "switch off" in turns(state, "V07")


def test_7_unknown_cost(state, result):
    assert "do not have that information" in turns(state, "V08")
    assert result["V08"]["status"] == "confirmed" and result["V08"]["needs_human"]


def test_8_opt_out(state, result):
    assert result["V09"]["needs_human"] and "not call you again" in turns(state, "V09")


def test_waitlist_and_no_double_booking(state, result):
    keys = [(s["technician_id"], s["slot"]) for s in state["schedule"]]
    assert len(keys) == len(set(keys)) and len(keys) <= 12
    assert result["W1"]["status"] == "confirmed" and result["W3"]["status"] == "confirmed"
    assert all(d["reason"] for d in state["decisions"])


def test_model_cannot_downgrade_safety():
    class Careless:
        enabled, strict = True, False

        class extractor:
            @staticmethod
            def invoke(_):
                return Extraction()

    assert extract(Careless(), "there is smoke coming out", "").urgent
    assert extract(Careless(), "do not call me again", "").do_not_call


def test_rag_answers_only_what_is_written():
    faq = FAQ(NoLLM())
    assert "299" in faq.answer("What is the visit charge?")["answer"]
    assert not faq.answer("How much will the repair cost?")["answered"]


def test_jsonl_samples_match_schema():
    lines = Path("finetune/samples.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 10
    for line in lines:
        Extraction.model_validate_json(json.loads(line)["messages"][-1]["content"])


@pytest.mark.skipif(not os.getenv("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 with both databases running")
def test_databases_reject_concurrent_double_booking():
    state = run_campaign(DatabaseStore(), llm=NoLLM())
    store = DatabaseStore()
    date = state["date"]
    store.pg.execute("DELETE FROM schedule WHERE visit_date = %s", [date])

    def attempt(i):
        return DatabaseStore().book({"slot": "09-11", "technician_id": "T1", "customer_id": f"C{i:02d}",
                                     "ref": "x", "status": "held", "reason": "race"}, date)

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(1, 9))) == 1
    assert store.mongo.decision_logs.count_documents({"run_id": state["run_id"], "needs_human": True}) > 0


def test_human_handoff_pauses_resumes_and_saves():
    store, seen = MemoryStore(), []

    def reviewer(pending):
        assert not store.docs["decision_logs"]  # nothing is finalised while paused
        seen.extend(pending)
        return {pending[0]["ref"]: "called the customer"}

    run_campaign(store, llm=NoLLM(), reviewer=reviewer)
    assert seen[0]["priority"] == "urgent"
    assert any(d.get("human_note") == "called the customer" for d in store.docs["decision_logs"])
    assert store.docs["transcripts"] and store.docs["extractions"]
