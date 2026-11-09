from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
)

from moodle_ai_agent.application.databases import conversation_database


SYSTEM_PROMPT = """
You are a helpful AI student assistant integrated with Moodle.

Help students understand their course materials, organize their studies,
and answer academic questions clearly.

Be accurate. If you don't know something, say so.
"""


class ConversationNotFoundError(Exception):
    pass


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
    ) -> str:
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

        conversation_database.add_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
        )

        result = await self.agent.ainvoke(
            {
                "messages": [
                    SystemMessage(content=SYSTEM_PROMPT),
                    *history,
                    HumanMessage(content=content),
                ]
            }
        )

        assistant_response = result["messages"][-1].content

        if not isinstance(assistant_response, str):
            raise TypeError("Agent returned a non-text response")

        conversation_database.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=assistant_response,
        )

        return assistant_response