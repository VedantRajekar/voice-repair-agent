"""Structured output contracts."""
from typing import Literal

from pydantic import BaseModel, Field

Slot = Literal["09-11", "11-13", "14-16", "16-18"]


class Extraction(BaseModel):
    """What one customer reply means."""
    problem: str | None = Field(None, description="Appliance problem, short English phrase")
    landmark: str | None = Field(None, description="Address landmark")
    slot: Slot | None = Field(None, description="Preferred visit slot")
    slot_certainty: Literal["clear", "vague", "none"] = "none"
    day: Literal["tomorrow", "other"] = "tomorrow"
    not_home: bool = False
    cancel: bool = False
    do_not_call: bool = False
    urgent: bool = Field(False, description="Safety risk: burning smell, smoke, sparks, shock, gas")
    question: str | None = Field(None, description="A question the customer asked, if any")
    language: Literal["en", "hi", "hinglish"] = "en"


class FaqAnswer(BaseModel):
    answerable: bool = Field(description="True only if the context states the answer to this exact question")
    answer: str = ""
    source: str = Field("", description="Heading of the context section used")
