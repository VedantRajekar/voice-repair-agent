"""Calling agent: IVR menu, retries, and a record of every response."""
from app.extract import apply_safety
from app.schemas import Extraction

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
REPLIES = {
    "1": ("confirmed", "Thank you. Your visit is confirmed."),
    "2": ("cancelled", "Okay, we will not visit tomorrow. You can book again any time."),
    "3": ("reschedule", "Sure, let us find another time."),
}
MAX_DIALS, MAX_KEYS = 2, 3


def call(phone, visit_ref: str) -> tuple[str, list[dict]]:
    """Return (outcome, responses). Every dial and key press becomes a response row."""
    log: list[dict] = []

    def record(attempt, key, outcome):
        log.append({"ref": visit_ref, "attempt": attempt, "key": key, "outcome": outcome})

    for attempt in range(1, MAX_DIALS + 1):
        if phone.dial():
            break
        record(attempt, None, "no_answer")
    else:
        return "no_answer", log

    for attempt in range(1, MAX_KEYS + 1):
        phone.say(MENU)
        key = phone.press()
        if key and apply_safety(Extraction(), key).do_not_call:  # spoken instead of pressed
            record(attempt, key, "do_not_call")
            phone.say("Understood. We will not call you again.")
            return "do_not_call", log
        if key in REPLIES:
            outcome, message = REPLIES[key]
            record(attempt, key, outcome)
            phone.say(message)
            return outcome, log
        record(attempt, key, "wrong_key" if key else "no_input")
        if attempt < MAX_KEYS:
            phone.say("Sorry, that is not a valid choice.")
    phone.say("Our team member will call you shortly.")
    return "invalid_input", log
