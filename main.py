"""python main.py [--live V01 ...] [--only V07] [--review] [--no-db] [--fail-demo] [--keep-optouts]"""
import argparse
import os

from langchain_core.tracers.langchain import wait_for_all_tracers

from app.campaign import run_campaign
from app.db import DatabaseStore, MemoryStore
from app.telephony import ConsolePhone


def review(pending: list[dict]) -> dict:
    print("\n=== HUMAN HANDOFF (graph paused) ===")
    return {p["ref"]: input(f"{p['ref']} [{p['priority']}] {p['reason']}\n  note: ") for p in pending}


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--only", help="run one visit, e.g. V07")
    args.add_argument("--live", nargs="*", default=[], help="you play these visits")
    args.add_argument("--review", action="store_true", help="resolve the human queue interactively")
    args.add_argument("--no-db", action="store_true", help="in-memory store")
    args.add_argument("--fail-demo", action="store_true", help="force an LLM error for a failed trace")
    args.add_argument("--keep-optouts", action="store_true")
    a = args.parse_args()
    if a.fail_demo:
        os.environ.update(LLM_STRICT="1", LLM_MODEL="model-that-does-not-exist")
        a.only = a.only or "V01"
        a.no_db = True

    store = MemoryStore() if a.no_db else DatabaseStore()
    names = {}
    try:
        state = run_campaign(
            store, only=a.only, keep_optouts=a.keep_optouts, reviewer=review if a.review else None,
            phone_factory=lambda ref: ConsolePhone(ref) if ref in a.live else None)
    finally:
        wait_for_all_tracers()  # flush LangSmith, including failed runs

    names = {c["id"]: c["name"] for c in state["data"]["customers"]}
    for t in state["transcripts"]:
        if t["ref"] not in a.live:
            print(f"\n--- {t['ref']}")
            for turn in t["turns"]:
                print(f"  {turn['who']:>8}: {turn['text']}")
    print("\n=== DECISIONS ===")
    for d in state["decisions"]:
        human = " [HUMAN]" if d["needs_human"] else ""
        print(f"{d['ref']:4} {d['status']:9} {d['slot'] or '-':6}{human} {d['reason']}")
    print("\n=== TOMORROW BY TECHNICIAN ===")
    for s in sorted(state["schedule"], key=lambda s: (s["technician_id"], s["slot"])):
        print(f"{s['technician_id']} {s['slot']} {names[s['customer_id']]:16} {s['status']}")


if __name__ == "__main__":
    main()
