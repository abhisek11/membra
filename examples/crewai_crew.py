"""CrewAI with Membra hooks.

    pip install 'membra-guard[crewai]'
    OPENAI_API_KEY=... python examples/crewai_crew.py
"""
from crewai import Agent, Crew, Task

from membra.integrations.crewai import install_hooks, task_guardrail

install_hooks()
writer = Agent(role="Writer", goal="Write short notes", backstory="Concise and careful.")
task = Task(description="Write two lines about AI agent safety.", expected_output="Two lines.",
            agent=writer, guardrail=task_guardrail())
print(Crew(agents=[writer], tasks=[task]).kickoff())
