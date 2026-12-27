"""Phone simulation. A Twilio or Exotel adapter would implement the same four methods."""
from app.config import get


class ScriptedPhone:
    """Plays a customer from data: answers, key presses and replies."""

    def __init__(self, script: dict):
        self.answers = script.get("answers", True)
        self.keys = list(script.get("keys", []))
        self.replies = list(script.get("replies", []))
        self.transcript: list[dict] = []

    def _log(self, who: str, text: str) -> None:
        self.transcript.append({"who": who, "text": text})

    def dial(self) -> bool:
        self._log("system", "call answered" if self.answers else "no answer")
        return self.answers

    def say(self, text: str) -> None:
        self._log("agent", text)

    def press(self) -> str | None:
        key = self.keys.pop(0) if self.keys else None
        self._log("customer", f"[key] {key}")
        return key

    def listen(self) -> str | None:
        reply = self.replies.pop(0) if self.replies else None
        self._log("customer", reply or "[silence]")
        return reply


class ConsolePhone(ScriptedPhone):
    """You play the customer. Type @file.wav to send speech instead of text."""

    def __init__(self, name: str):
        super().__init__({})
        self.name = name

    def dial(self) -> bool:
        self.answers = input(f"\n[ringing {self.name}] answer? (y/n) ").strip().lower() != "n"
        return super().dial()

    def say(self, text: str) -> None:
        print(f"AGENT: {text}")
        super().say(text)

    def press(self) -> str | None:
        self.keys = [input("KEY: ").strip() or None]
        return super().press()

    def listen(self) -> str | None:
        text = input("YOU: ").strip()
        if text.startswith("@"):
            text = transcribe(text[1:])
            print(f"(heard) {text}")
        self.replies = [text or None]
        return super().listen()


def transcribe(path: str) -> str:
    """Speech to text (Hindi or English) with an OpenAI-compatible Whisper endpoint."""
    from openai import OpenAI
    client = OpenAI(api_key=get("LLM_API_KEY"), base_url=get("LLM_BASE_URL", "https://api.groq.com/openai/v1"))
    with open(path, "rb") as audio:
        return client.audio.transcriptions.create(file=audio, model=get("STT_MODEL", "whisper-large-v3")).text
