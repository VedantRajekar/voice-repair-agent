"""Decision agent: explicit rules, one-line reason per choice, no LLM (must be auditable)."""
from app.agents.calling import call
from app.config import SLOTS


def decide(case: dict) -> dict:
    """status: confirmed (dispatch) | held (reserved, do not dispatch) | released."""
    info, outcome = case.get("info") or {}, case["outcome"]
    flags = info.get("flags", [])
    booked = case["visit"]["slot"]

    def result(status, reason, human=False, slot=booked, priority="normal"):
        return {"ref": case["visit"]["id"], "customer_id": case["visit"]["customer_id"], "status": status,
                "slot": None if status == "released" else slot, "needs_human": human,
                "priority": priority, "reason": reason}

    if "urgent" in flags:
        return result("held", "Safety risk reported: human must call now before any visit.", True, priority="urgent")
    if outcome == "do_not_call" or "do_not_call" in flags:
        return result("held", "Opted out of calls: no more calls; staff to verify the visit another way.", True)
    if outcome == "cancelled":
        return result("released", "Customer cancelled with key 2.")
    if outcome == "no_answer":
        return result("held", "No answer after 2 attempts: unconfirmed, needs a callback.", True)
    if outcome == "invalid_input":
        return result("held", "No valid key after 3 tries: needs a callback.", True)
    if info.get("release"):
        if info.get("cancelled"):
            why = "Will not be home and chose to cancel" if "not_home" in flags else "Cancelled during the call"
            return result("released", f"{why}: slot freed for the waiting list.")
        if "not_home" in flags:
            return result("released", "Customer will not be home and gave no new time: slot freed, rebook by phone.", True)
        if "other_day" in flags:
            return result("released", "Customer wants another day: slot freed, staff to rebook.", True)
        return result("released", "Customer gave no time for tomorrow: slot freed.", True)
    if "unclear" in flags:
        return result("held", "Time or details unclear: slot reserved until a human confirms.", True)

    slot = info["slot"]
    reason = f"Rescheduled by customer to {slot}." if slot != booked else "Confirmed with details."
    if "unanswered_question" in flags:
        return result("confirmed", f"{reason} A question not in the FAQ is passed to a human.", True, slot)
    return result("confirmed", reason, False, slot)


def assign_technicians(decisions: list[dict], technicians: list[str]) -> list[dict]:
    """Give every non-released decision a free technician in its slot."""
    schedule, used = [], set()
    # customers who keep their booked slot are placed first; urgent before others
    for d in sorted((d for d in decisions if d["slot"]), key=lambda d: (d["priority"] != "urgent", d["ref"])):
        tech = next((t for t in technicians if (t, d["slot"]) not in used), None)
        if tech is None:
            d.update(status="released", needs_human=True, slot=None, reason="No technician free: human to rebook.")
            continue
        used.add((tech, d["slot"]))
        schedule.append({**d, "technician_id": tech})
    return schedule


def fill_from_waitlist(schedule: list[dict], freed: list[str], waitlist: list[dict],
                       technicians: list[str], phone_for) -> tuple[list, list, list, list]:
    """Offer each freed slot to waiting customers in priority order; book only if they accept."""
    decisions, responses, transcripts = [], [], []
    called: set[str] = set()
    for slot in sorted(freed, key=SLOTS.index):
        tech = next((t for t in technicians
                     if not any(s["technician_id"] == t and s["slot"] == slot for s in schedule)), None)
        if tech is None:
            continue
        for person in sorted(waitlist, key=lambda w: w["priority"]):
            if person["id"] in called or slot not in person["preferred_slots"] or person.get("do_not_call"):
                continue
            called.add(person["id"])
            phone = phone_for(person["id"])
            outcome, log = call(phone, person["id"])
            responses += log
            transcripts.append({"ref": person["id"], "turns": phone.transcript})
            row = {"ref": person["id"], "customer_id": person["customer_id"], "slot": slot,
                   "needs_human": False, "priority": "normal"}
            if outcome == "confirmed":
                row.update(status="confirmed", reason=f"Waiting-list priority {person['priority']} accepted freed slot {slot}.")
                schedule.append({**row, "technician_id": tech})
                decisions.append(row)
                break
            row.update(status="released", slot=None, needs_human=outcome == "do_not_call",
                       reason=f"Offered {slot}: {outcome.replace('_', ' ')}; trying the next person.")
            decisions.append(row)
    return schedule, decisions, responses, transcripts
