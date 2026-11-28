# Frameworks and orchestrators

## LangChain / LangGraph agents

```python
from langchain.agents import create_agent
from membra.integrations.langchain import MembraMiddleware

agent = create_agent(model, tools, middleware=[MembraMiddleware()])
```

Checks new human messages, model output, tool calls and tool results (sync and async).
For approval, pass `approver=`; it may call `langgraph.types.interrupt`.

Other options:

```python
from membra.integrations.langchain import MembraCallbackHandler   # any chain; raises on block
from membra.integrations.langgraph import guard_node, route_on_block  # hand-built graphs
```

Note: callback handlers see tool *start* and *end* but cannot rewrite content.

## LangSmith

```python
from membra import Guard
from membra.integrations.langsmith import LangSmithReporter

guard = Guard(listeners=[LangSmithReporter(feedback=True)])
```

Adds `membra:<action>` tags, rule metadata and optional feedback to the current run.
Inspected content is never sent.

## CrewAI

```python
from membra.integrations.crewai import install_hooks, task_guardrail

uninstall = install_hooks()
task = Task(..., guardrail=task_guardrail())
```

Hooks are process-wide. Needs CrewAI 1.15+.

## Anything else (OpenAI Agents SDK, AutoGen, LlamaIndex, your own loop)

```python
from membra.integrations import guard_tool

@guard_tool(guard)
def run_shell(command: str) -> str: ...
```

Place it under the framework's own tool decorator, and also `protect()` the model client.
