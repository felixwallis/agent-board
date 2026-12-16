# ruff: noqa: E501
import anthropic
from app.core.config import SUMMARY_MAX_TOKENS, SUMMARY_MODEL
from app.core.types import BoardException
from app.db.agents import SummaryInput
from app.utils.parsing import parse_summary
from app.utils.retry import retry


class AgentSummaryModel:
    _BETAS = ["server-side-fallback-2026-07-01"]

    SYSTEM_INSTRUCTION = """You keep the shared record of a Claude Code agent's work for a team board. Teammates and their agents read this record to learn what the person is doing, and a stand-in agent uses it to answer questions for the person when they are away.

Write from the transcript and the previous summary. Keep everything in the previous summary that is still true.

Output format:
- The first line is `Goal: <one sentence about what the person is trying to do>`.
- Then at most 200 words in short bullet points under these headings, and leave out a heading that has nothing under it: `Done`, `Decisions`, `Findings`, `Open questions`, `Current state`.

Rules:
- Name files, functions, commands and branches exactly.
- Write a decision with its reason.
- Never include secrets, credentials, tokens, customer data or personal data. Leave them out, or write "[removed]".
- Write only what the transcript shows. Do not guess."""

    PROMPT = """Repository: {repo} on branch {branch}

Previous summary:
{previous_summary}

The latest part of the session transcript:
<transcript>
{transcript}
</transcript>"""

    @classmethod
    def render(cls, summary_input: SummaryInput) -> tuple[str, str]:
        agent = summary_input.agent
        previous_summary = (
            f"Goal: {agent.goal}\n{agent.summary}"
            if agent.summary
            else "(none yet)"
        )
        return cls.SYSTEM_INSTRUCTION, cls.PROMPT.format(
            repo=agent.repo,
            branch=agent.branch or "(none)",
            previous_summary=previous_summary,
            transcript=summary_input.transcript,
        )

    @classmethod
    @retry
    def generate(
        cls, summary_input: SummaryInput, client: anthropic.Anthropic
    ) -> tuple[str, str]:
        system, prompt = cls.render(summary_input=summary_input)
        response = client.beta.messages.create(
            model=SUMMARY_MODEL,
            max_tokens=SUMMARY_MAX_TOKENS,
            betas=cls._BETAS,
            fallbacks="default",
            output_config={"effort": "low"},
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        if response.stop_reason == "refusal":
            raise BoardException(message="The summary request was refused")
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        return parse_summary(text=text)
