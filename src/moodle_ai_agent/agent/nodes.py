from moodle_ai_agent.agent.state import AgentState
from langchain_openrouter import ChatOpenRouter


def create_nodes(model: ChatOpenRouter):

    async def call_model(state: AgentState):
        response = await model.ainvoke(state["messages"])

        return {
            "messages": [response]
        }

    return {
        "call_model": call_model
    }