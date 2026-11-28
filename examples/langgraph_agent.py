"""A LangChain agent with Membra middleware.

    pip install 'membra-guard[langchain]' langchain-openai
    OPENAI_API_KEY=... MODEL=openai:<model> python examples/langgraph_agent.py
"""
import os

from langchain.agents import create_agent
from langchain_core.tools import tool

from membra.integrations.langchain import MembraMiddleware


@tool
def lookup(topic: str) -> str:
    """Look up a topic."""
    return f"Notes about {topic}."


agent = create_agent(os.environ["MODEL"], [lookup], middleware=[MembraMiddleware()])
result = agent.invoke({"messages": [("user", "Look up LangGraph and summarise it.")]})
print(result["messages"][-1].content)
