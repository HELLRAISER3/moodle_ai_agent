import pytest

from unittest.mock import AsyncMock, Mock

from langchain_core.messages import AIMessage

from moodle_ai_agent.application.conversation_service import (
    ConversationService,
    ConversationNotFoundError,
)


@pytest.mark.asyncio
async def test_users_have_independent_conversations(monkeypatch):
    import moodle_ai_agent.application.conversation_service as service_module

    # Fake shared agent.
    agent = Mock()
    agent.ainvoke = AsyncMock(
        return_value={
            "messages": [
                AIMessage(content="Hello! How can I help?")
            ]
        }
    )

    monkeypatch.setattr(
        service_module.conversation_database,
        "get_conversation",
        Mock(return_value={"id": 1, "user_id": 10}),
    )

    monkeypatch.setattr(
        service_module.conversation_database,
        "get_messages",
        Mock(return_value=[]),
    )

    add_message_mock = Mock()
    monkeypatch.setattr(
        service_module.conversation_database,
        "add_message",
        add_message_mock,
    )

    service = ConversationService(agent)

    reply = await service.send_message(
        user_id=10,
        conversation_id=1,
        content="Hello!",
    )

    assert reply.content == "Hello! How can I help?"
    assert reply.sources == []

    # User message + assistant response.
    assert add_message_mock.call_count == 2

    # The same agent instance handles the invocation for this user.
    agent.ainvoke.assert_awaited_once()
    assert agent.ainvoke.await_args.args[0]["user_id"] == 10


@pytest.mark.asyncio
async def test_user_cannot_access_another_users_conversation(monkeypatch):
    import moodle_ai_agent.application.conversation_service as service_module

    agent = Mock()
    agent.ainvoke = AsyncMock()

    monkeypatch.setattr(
        service_module.conversation_database,
        "get_conversation",
        Mock(return_value=None),
    )

    service = ConversationService(agent)

    with pytest.raises(ConversationNotFoundError):
        await service.send_message(
            user_id=20,
            conversation_id=1,
            content="Hello!",
        )

    agent.ainvoke.assert_not_awaited()