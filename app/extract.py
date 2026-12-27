"""Reply -> Extraction. LLM first; safety rules are always applied on top.

The rule parser is also the offline fallback. It is deliberately simple and will
miss phrasing that the model understands.
"""
import logging
import re

from app.schemas import Extraction

log = logging.getLogger(__name__)

URGENT = r"burning|smoke|spark|electric shock|current lag|short circuit|fire\b|gas leak|jalne|jal ?ne|dhua|chingari|जलने|धुआ|धुआँ|चिंगारी|करंट|गैस लीक"
DO_NOT_CALL = r"do not call|don'?t call|stop calling|never call|call mat|mat call|phone mat|कॉल मत|फ़ोन मत|फोन मत"
NOT_HOME = r"not be (at )?home|won'?t be (at )?home|not (at )?home|ghar (pe|par) nahi|घर पर नहीं|घर पे नहीं"
CANCEL = r"\bcancel|रद्द|कैंसल"
VAGUE = r"maybe|may be|sometime|not sure|around|shayad|dekhte|kabhi|शायद"
OTHER_DAY = r"day after|next week|parso|परसों|agle hafte|monday|sunday"
QUESTION = r"how much|price|cost|charge|kitna|kitne|कितना|कितने|warranty|upi|payment|kab aayega"
SLOT_PATTERNS = [
    ("09-11", r"\b9\s*(to|-|se)\s*11\b|morning|subah|सुबह"),
    ("11-13", r"\b11\s*(to|-|se)\s*1\b|before lunch|late morning"),
    ("14-16", r"\b2\s*(to|-|se)\s*4\b|after lunch|afternoon|dopahar|दोपहर|\b[23]\s*(pm|baje|बजे)"),
    ("16-18", r"\b4\s*(to|-|se)\s*6\b|evening|shaam|शाम|\b[45]\s*(pm|baje|बजे)"),
]
APPLIANCE = r"\bac\b|fridge|refrigerator|washing|machine|microwave|geyser|\btv\b|cooler|फ्रिज|मशीन|गीज़र|कूलर|एसी"


def _find(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, re.I))


def rule_extract(reply: str) -> Extraction:
    clauses = [c.strip() for c in re.split(r"[,.;।!]|\band\b", reply) if c.strip()]
    problem = next((c for c in clauses if _find(APPLIANCE, c) and not _find(r"near |ke paas|के पास", c)), None)
    mark = re.search(r"((?:near|opposite|behind|beside|next to)\s+[^,.;।]+)|([^,.;।]+?\s(?:ke paas|ke samne|के पास|के सामने))", reply, re.I)
    slot = next((s for s, p in SLOT_PATTERNS if _find(p, reply)), None)
    return Extraction(
        problem=problem, landmark=mark.group(0).strip() if mark else None, slot=slot,
        slot_certainty="clear" if slot else "none",
        day="other" if _find(OTHER_DAY, reply) else "tomorrow",
        cancel=_find(CANCEL, reply),
        question=next((s for s in re.split(r"(?<=[?.।])\s+", reply) if _find(QUESTION, s)), None),
        language="hi" if re.search(r"[\u0900-\u097F]", reply) else "en",
    )


def apply_safety(result: Extraction, reply: str) -> Extraction:
    """Deterministic overrides: a model must never downgrade these."""
    update = {
        "urgent": result.urgent or _find(URGENT, reply),
        "do_not_call": result.do_not_call or _find(DO_NOT_CALL, reply),
        "not_home": result.not_home or _find(NOT_HOME, reply),
    }
    if result.slot and _find(VAGUE, reply):
        update["slot_certainty"] = "vague"
    return result.model_copy(update=update)


def extract(llm, reply: str, asked: str) -> Extraction:
    if llm.enabled:
        try:
            return apply_safety(llm.extractor.invoke({"reply": reply, "asked": asked}), reply)
        except Exception as error:  # provider, network or schema failure
            if llm.strict:
                raise
            log.warning("LLM extraction failed (%s); using rules", type(error).__name__)
    return apply_safety(rule_extract(reply), reply)
