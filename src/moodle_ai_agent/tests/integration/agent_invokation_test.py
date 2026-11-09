import asyncio
import pytest
from langchain_core.messages import HumanMessage
from moodle_ai_agent.agent.graph import build_agent
from moodle_ai_agent.logger import logger

@pytest.mark.asyncio
async def test_agent_invokation():
    agent = build_agent()

    result = await agent.ainvoke({
        "messages": [
            HumanMessage(content="Hello! What can you do?")
        ]
    })

    response_content = result["messages"][-1].content
    logger.debug(response_content)
    
    assert response_content is not None
    assert len(response_content) > 0