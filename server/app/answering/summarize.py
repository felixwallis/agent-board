import logging
from dataclasses import dataclass

import anthropic
from app.answering.connections import scan_org
from app.core.types import BoardException
from app.db.agents import fetch_summary_input, save_agent_summary
from app.models.agent_summary import AgentSummaryModel
from app.notify.notifiers import Notifier
from sqlalchemy import Engine
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SummaryContext:
    engine: Engine
    anthropic_client: anthropic.Anthropic
    notifier: Notifier


def summarize_agent(agent_id: str, context: SummaryContext) -> None:
    with Session(context.engine) as session:
        summary_input = fetch_summary_input(session=session, agent_id=agent_id)
    if not summary_input.transcript:
        logger.info(f"Session {agent_id} has nothing new to summarise")
        return
    goal, summary = AgentSummaryModel.generate(
        summary_input=summary_input, client=context.anthropic_client
    )
    with Session(context.engine) as session:
        save_agent_summary(
            session=session, agent_id=agent_id, goal=goal, summary=summary
        )
    logger.info(f"Summarised session {agent_id}")
    try:
        scan_org(
            agent_id=agent_id,
            engine=context.engine,
            client=context.anthropic_client,
            notifier=context.notifier,
        )
    except BoardException:
        logger.exception(f"The org scan failed for {agent_id}")
