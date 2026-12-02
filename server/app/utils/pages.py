# ruff: noqa: E501
import html
import re

from app.core.types import QuestionRecord

PAGE_STYLE = """
:root { --text: #1f2328; --muted: #59636e; --line: #d1d9e0; --panel: #f6f8fa; --accent: #0969da; --page: #ffffff; }
@media (prefers-color-scheme: dark) {
  :root { --text: #e6edf3; --muted: #9198a1; --line: #3d444d; --panel: #151b23; --accent: #4493f8; --page: #0d1117; }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--text); font: 16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
main { max-width: 760px; margin: 0 auto; padding: 32px 16px 64px; }
h1 { font-size: 22px; line-height: 1.35; margin: 0 0 8px; }
h2 { font-size: 15px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin: 32px 0 8px; }
.meta { color: var(--muted); font-size: 14px; }
.status { display: inline-block; padding: 1px 8px; border: 1px solid var(--line); border-radius: 999px; font-size: 13px; }
.summary { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 12px 16px; }
code { font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--panel); border: 1px solid var(--line); border-radius: 4px; padding: 0 4px; }
ul { padding-left: 20px; }
.message { border-left: 3px solid var(--line); padding: 2px 12px; margin: 8px 0; }
.author { color: var(--muted); font-size: 14px; }
"""

STATUS_LABELS = {
    "pending": "The stand-in is working on it",
    "answered": "Answered",
    "escalated": "Waiting for the teammate",
}


def render_question_page(question: QuestionRecord) -> str:
    full_answer = question.answer or question.stand_in_guess
    sections = [
        f"<h1>{render_text(text=question.text)}</h1>",
        f'<p class="meta">{escape(question.asker_email)} asked '
        f"{escape(question.recipient_email)} · <code>"
        f"{escape(question.repo)}</code> · "
        f'<span class="status">{STATUS_LABELS[question.status]}</span></p>',
    ]
    if question.summary:
        sections.append(
            f'<h2>Summary</h2><div class="summary">'
            f"{render_text(text=question.summary)}</div>"
        )
    if full_answer:
        sections.append(
            f"<h2>{answer_heading(question=question)}</h2>"
            f"{render_text(text=full_answer)}"
        )
    if question.sources:
        sections.append(
            "<h2>Sources</h2><ul>"
            + "".join(
                f"<li><code>{escape(source)}</code></li>"
                for source in question.sources
            )
            + "</ul>"
        )
    if question.messages:
        sections.append(
            "<h2>Conversation</h2>"
            + "".join(
                f'<div class="message"><div class="author">'
                f"{escape(message.author_email)}</div>"
                f"{render_text(text=message.text)}</div>"
                for message in question.messages
            )
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>Agent board question</title><style>{PAGE_STYLE}</style>"
        f"</head><body><main>{''.join(sections)}</main></body></html>"
    )


def answer_heading(question: QuestionRecord) -> str:
    if question.answered_by == "human":
        return f"Answer from {escape(question.recipient_email)}"
    if question.answered_by == "stand_in":
        return "Stand-in's answer"
    return "Stand-in's analysis"


def render_text(text: str) -> str:
    blocks = [block for block in text.strip().split("\n\n") if block.strip()]
    return "".join(render_block(block=block) for block in blocks)


def render_block(block: str) -> str:
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    if all(line.startswith(("- ", "* ")) for line in lines):
        items = "".join(
            f"<li>{render_inline(text=line[2:])}</li>" for line in lines
        )
        return f"<ul>{items}</ul>"
    return f"<p>{'<br>'.join(render_inline(text=line) for line in lines)}</p>"


def render_inline(text: str) -> str:
    escaped = escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)


def escape(text: str) -> str:
    return html.escape(text, quote=True)
