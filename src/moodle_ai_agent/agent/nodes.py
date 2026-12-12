import asyncio

from langchain_core.messages import HumanMessage, SystemMessage

from moodle_ai_agent.agent.prompts import build_system_prompt
from moodle_ai_agent.agent.retriever import Retriever
from moodle_ai_agent.agent.state import AgentState
from moodle_ai_agent.logger import logger


def _last_user_text(messages) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            content = message.content

            if isinstance(content, str):
                return content.strip()

            return " ".join(
                part["text"]
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ).strip()

    return ""


def _recent_user_text(messages, count: int = 3) -> str:
    """The last few things the student said, to recognise which course a
    follow-up question like "and the second module?" is about."""
    texts = [
        message.content
        for message in messages
        if isinstance(message, HumanMessage) and isinstance(message.content, str)
    ]

    return " ".join(texts[-count:])


def create_nodes(model, retriever: Retriever | None = None, course_outline=None):

    async def retrieve(state: AgentState):
        user_id = state.get("user_id")
        query = _last_user_text(state["messages"])

        outline = None

        if course_outline is not None and user_id is not None:
            try:
                outline = await asyncio.to_thread(
                    course_outline.for_user, user_id, _recent_user_text(state["messages"])
                ) or None
            except Exception:
                # The outline is a bonus; never fail the chat because of it.
                logger.exception("Could not build course outline for user %s", user_id)

        if retriever is None or user_id is None or not query:
            return {"retrieved": None, "retrieval_failed": False, "outline": outline}

        try:
            chunks = await retriever.aretrieve(user_id, query)
        except Exception:
            # Chat should keep working if the vector store is down.
            logger.exception("Retrieval failed for user %s", user_id)
            return {"retrieved": None, "retrieval_failed": True, "outline": outline}

        return {"retrieved": chunks, "retrieval_failed": False, "outline": outline}

    async def call_model(state: AgentState):
        system_prompt = build_system_prompt(
            state.get("retrieved"),
            retrieval_failed=state.get("retrieval_failed", False),
            outline=state.get("outline"),
        )

        response = await model.ainvoke(
            [SystemMessage(content=system_prompt), *state["messages"]]
        )

        return {
            "messages": [response]
        }

    return {
        "retrieve": retrieve,
        "call_model": call_model,
    }