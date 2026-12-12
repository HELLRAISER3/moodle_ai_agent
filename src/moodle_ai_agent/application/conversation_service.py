from dataclasses import asdict, dataclass

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
)

from moodle_ai_agent.agent.retriever import Source
from moodle_ai_agent.application.databases import conversation_database


class ConversationNotFoundError(Exception):
    pass


def _title_from(question: str, max_chars: int = 50) -> str:
    one_line = " ".join(question.split())

    return one_line if len(one_line) <= max_chars else one_line[: max_chars - 1].rstrip() + "…"


@dataclass(frozen=True)
class ChatReply:
    content: str
    sources: list[Source]


class ConversationService:
    def __init__(self, agent):
        self.agent = agent

    def create_conversation(self, user_id: int) -> int:
        return conversation_database.create_conversation(user_id)

    async def send_message(
        self,
        user_id: int,
        conversation_id: int,
        content: str,
    ) -> ChatReply:
        content = content.strip()

        if not content:
            raise ValueError("Message cannot be empty")

        # 1. Verify that this conversation belongs to the user.
        conversation = conversation_database.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if conversation is None:
            raise ConversationNotFoundError(
                f"Conversation {conversation_id} not found"
            )

        previous_messages = conversation_database.get_messages(
            conversation_id=conversation_id,
            limit=30,
        )

        history = []

        for message in previous_messages:
            if message["role"] == "user":
                history.append(HumanMessage(content=message["content"]))

            elif message["role"] == "assistant":
                history.append(AIMessage(content=message["content"]))

            elif message["role"] == "system":
                history.append(SystemMessage(content=message["content"]))

        result = await self.agent.ainvoke(
            {
                "messages": [
                    *history,
                    HumanMessage(content=content),
                ],
                "user_id": user_id,
            }
        )

        assistant_response = result["messages"][-1].content

        if not isinstance(assistant_response, str):
            raise TypeError("Agent returned a non-text response")

        sources = [
            Source(label=document.label, location="", score=1.0)
            for document in result.get("documents") or []
        ]
        sources += [
            chunk.source
            for chunk in result.get("retrieved") or []
            if chunk.source.label not in {source.label for source in sources}
        ]

        # Saved together, after success, so a failed model call leaves no
        # unanswered message in the history.
        conversation_database.add_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
        )
        conversation_database.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=assistant_response,
            metadata={"sources": [asdict(source) for source in sources]},
        )

        # The first question names the conversation.
        if (
            "title" in conversation.keys()
            and conversation["title"] == conversation_database.DEFAULT_TITLE
        ):
            conversation_database.rename_conversation(
                conversation_id, user_id, _title_from(content)
            )

        return ChatReply(content=assistant_response, sources=sources)