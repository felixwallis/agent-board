import re

from app.core.config import GIST_MINIMUM_LENGTH
from app.core.types import QuestionRecord

SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")
MARKUP = re.compile(r"^\s*(?:#{1,6}|[-*])\s+|`|\*\*", re.MULTILINE)


def question_gist(question: QuestionRecord, recipient: str) -> str:
    if question.status == "pending":
        return first_sentence(text=question.text)
    if question.status == "escalated":
        return find_need(
            text=question.summary or question.text, recipient=recipient
        )
    if question.answered_by == "human":
        return first_sentence(text=question.answer)
    return first_sentence(text=question.summary or question.answer)


def find_need(text: str, recipient: str) -> str:
    need = f"{recipient} needs to "
    return next(
        (
            sentence.partition(";")[0].removesuffix(".") + "."
            for sentence in split_sentences(text=text)
            if sentence.startswith(need)
        ),
        first_sentence(text=text),
    )


def rest_of_summary(summary: str, gist: str) -> str:
    if not gist:
        return ""
    before, _, after = plain_text(text=summary).partition(
        gist.removesuffix(".")
    )
    after = after.lstrip(" ;.")
    parts = [before.strip(), after[:1].upper() + after[1:]]
    return " ".join(part for part in parts if part)


def first_sentence(text: str) -> str:
    gist = ""
    for sentence in split_sentences(text=text):
        gist = f"{gist} {sentence}".strip()
        if len(gist) >= GIST_MINIMUM_LENGTH:
            return gist
    return gist


def split_sentences(text: str) -> list[str]:
    return SENTENCE_END.split(plain_text(text=text))


def plain_text(text: str) -> str:
    return " ".join(MARKUP.sub("", text).split())
