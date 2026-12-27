"""Retrieval over the FAQ and price list (BM25), with a grounded answer or a handoff."""
import logging
import re
from pathlib import Path

from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langsmith import traceable

log = logging.getLogger(__name__)
FAQ_PATH = Path(__file__).resolve().parent.parent / "data" / "faq.md"
UNKNOWN = "I do not have that information. I am passing your question to our team, who will call you."


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class FAQ:
    def __init__(self, llm):
        self.llm = llm
        docs = []
        for block in FAQ_PATH.read_text(encoding="utf-8").split("## ")[1:]:
            title, match, body = block.strip().split("\n", 2)
            docs.append(Document(page_content=body.strip(), metadata={
                "title": title, "match": [m.strip() for m in match.removeprefix("Match:").split(",")]}))
        # index the match phrases too, so Hinglish wording can find English entries
        self.retriever = BM25Retriever.from_texts(
            [f"{d.metadata['title']} {' '.join(d.metadata['match'])} {d.page_content}" for d in docs],
            metadatas=[{**d.metadata, "body": d.page_content} for d in docs], preprocess_func=_words, k=3)

    @traceable(name="faq_rag")
    def answer(self, question: str) -> dict:
        hits = self.retriever.invoke(question)
        context = [{"title": d.metadata["title"], "text": d.metadata["body"]} for d in hits]
        result = {"question": question, "answered": False, "answer": UNKNOWN, "source": None, "context": context}
        if self.llm.enabled:
            try:
                out = self.llm.answerer.invoke({"question": question, "context": "\n".join(
                    f"[{c['title']}] {c['text']}" for c in context)})
                if out.answerable and out.source.strip("[] ") in {c["title"] for c in context}:
                    result.update(answered=True, answer=out.answer, source=out.source.strip("[] "))
                return result
            except Exception as error:
                if self.llm.strict:
                    raise
                log.warning("LLM answer failed (%s); using rules", type(error).__name__)
        for doc in hits:  # offline: answer only on an explicit phrase match
            if any(re.search(rf"\b{re.escape(p)}\b", question, re.I) for p in doc.metadata["match"]):
                result.update(answered=True, answer=doc.metadata["body"], source=doc.metadata["title"])
                break
        return result
