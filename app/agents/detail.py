"""Detail agent: collect problem, landmark and slot; handle everything said along the way."""
import re

from app.config import SLOTS
from app.extract import extract

ASK_ALL = ("Please tell me the appliance problem, an address landmark and your preferred time: "
           "9-11, 11-1, 2-4 or 4-6.")
ASK = {"problem": "What is the problem with the appliance?",
       "landmark": "What is a landmark near your address?",
       "slot": "Which time suits you: 9-11, 11-1, 2-4 or 4-6?"}
SAFETY = ("This may be dangerous. Please switch off the appliance at the mains, unplug it only if safe, "
          "and keep away from it. A team member will call you immediately.")
LABEL = {"09-11": "9 to 11", "11-13": "11 to 1", "14-16": "2 to 4", "16-18": "4 to 6"}
YES = r"^\s*(yes|yeah|ok|okay|haan|han|ji|sure|हाँ|हां|जी)\b"
MAX_TURNS = 5


def collect(phone, llm, faq, booked_slot: str, free_slots: list[str]) -> dict:
    """Return details plus flags. `flags` lists every reason a human should look."""
    info = {"problem": None, "landmark": None, "slot": None,
            "language": "en", "release": False, "flags": [], "questions": [], "extractions": []}
    asked, asked_slot_check = ASK_ALL, False
    phone.say(asked)

    for _ in range(MAX_TURNS):
        reply = phone.listen()
        if reply is None:
            break
        pending = asked_slot_check and bool(re.search(YES, reply, re.I))
        got = extract(llm, reply, asked)
        info["extractions"].append({"reply": reply, "json": got.model_dump()})
        info["language"] = got.language
        info["problem"] = info["problem"] or got.problem
        info["landmark"] = info["landmark"] or got.landmark

        if got.do_not_call:
            info["flags"].append("do_not_call")
            phone.say("Understood. We will not call you again.")
            return info
        if got.urgent:
            info["problem"] = info["problem"] or reply
            info["flags"].append("urgent")
            phone.say(SAFETY)
            return info
        if got.question:
            answer = faq.answer(got.question)
            info["questions"].append(answer)
            phone.say(answer["answer"])
            if not answer["answered"]:
                info["flags"].append("unanswered_question")
        if got.cancel or got.day == "other":
            info.update(release=True, slot=None, cancelled=got.cancel)
            info["flags"] += [] if got.cancel else ["other_day"]
            phone.say("I have released tomorrow's slot." + ("" if got.cancel else " We will call to fix a new date."))
            return info
        if got.not_home:
            if "not_home" in info["flags"]:
                break
            info["flags"].append("not_home")
            asked = "Since you will not be home: should I cancel, or choose another time?"
            phone.say(asked)
            info["slot"] = None
            continue

        if pending:  # "yes" to "did you mean 2 to 4?"
            got = got.model_copy(update={"slot": info["tentative"], "slot_certainty": "clear"})
        if got.slot:
            if got.slot_certainty == "vague":
                info["tentative"] = got.slot
                if asked_slot_check:
                    break
                asked_slot_check = True
                asked = f"Did you mean {LABEL[got.slot]}? Please say yes or tell me a time."
                phone.say(asked)
                continue
            if got.slot != booked_slot and got.slot not in free_slots:
                info["flags"].append("slot_full")
                options = ", ".join(LABEL[s] for s in SLOTS if s in free_slots) or "none"
                asked = f"Sorry, {LABEL[got.slot]} is full. Free times are: {options}. Which one?"
                phone.say(asked)
                info["slot"] = None
                continue
            info["slot"] = got.slot
            if "not_home" in info["flags"]:
                info["flags"].remove("not_home")

        elif asked_slot_check:  # still no time after we asked to clarify
            break
        missing = [k for k in ("problem", "landmark", "slot") if not info[k]]
        if not missing:
            phone.say(f"Thank you. I have noted {LABEL[info['slot']]} tomorrow.")
            return info
        asked = ASK[missing[0]]
        phone.say(asked)

    # ran out of turns or the customer went quiet
    if "not_home" in info["flags"]:
        info.update(release=True, slot=None)
    elif not (info["problem"] and info["landmark"] and info["slot"]):
        info["flags"].append("unclear")
    phone.say("Thank you. A team member will call you to confirm.")
    return info
