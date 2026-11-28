"""The offline advisory snapshot for the AI-agent software stack."""
from __future__ import annotations

import gzip
import json
from importlib import resources
from pathlib import Path

from ..policy import config_dir
from .versions import is_affected

# Packages whose full advisory history ships with Membra. Add yours with a PR.
WATCHLIST: "dict[str, list[str]]" = {
    "PyPI": [
        "aiohttp", "anthropic", "autogen-agentchat", "autogen-core", "bentoml", "chromadb", "crewai",
        "crewai-tools", "dspy", "fastapi", "fastmcp", "gradio", "guardrails-ai", "haystack-ai",
        "huggingface-hub", "jinja2", "keras", "langchain", "langchain-community", "langchain-core",
        "langchain-experimental", "langflow", "langgraph", "langgraph-checkpoint",
        "langgraph-checkpoint-sqlite", "langsmith", "litellm", "llama-cpp-python", "llama-index",
        "llama-index-core", "mcp", "mlflow", "numpy", "ollama", "open-webui", "openai", "onnx",
        "pillow", "pydantic-ai", "pyyaml", "ray", "requests", "semantic-kernel", "smolagents",
        "starlette", "streamlit", "torch", "transformers", "urllib3", "vllm",
    ],
    "npm": [
        "@anthropic-ai/claude-code", "@anthropic-ai/sdk", "@google/gemini-cli", "@openai/codex",
        "@langchain/community", "@langchain/core", "@modelcontextprotocol/inspector",
        "@modelcontextprotocol/sdk", "@modelcontextprotocol/server-filesystem",
        "@modelcontextprotocol/server-git", "ai", "axios", "flowise", "langchain", "mcp-remote",
        "n8n", "next", "openclaw", "@xmldom/xmldom",
    ],
}


def user_snapshot_path() -> Path:
    return config_dir() / "advisories.json.gz"


class AdvisoryDB:
    def __init__(self, snapshot: dict):
        self.generated = snapshot.get("generated", "unknown")
        self.advisories = snapshot.get("advisories", [])
        self._index: "dict[tuple, list]" = {}
        for advisory in self.advisories:
            self._index.setdefault((advisory["eco"], normalise(advisory["pkg"])), []).append(advisory)

    @classmethod
    def load(cls, path: "Path | None" = None) -> "AdvisoryDB":
        """The newest of the bundled snapshot and ``membra cve update``'s copy."""
        if path:
            return cls(_read(Path(path).read_bytes()))
        snapshots = [_read(resources.files(__package__).joinpath("data/advisories.json.gz").read_bytes())]
        local = user_snapshot_path()
        if local.is_file():
            snapshots.append(_read(local.read_bytes()))
        return cls(max(snapshots, key=lambda s: s.get("generated", "")))

    def covers(self, ecosystem: str, name: str) -> bool:
        return normalise(name) in {normalise(n) for n in WATCHLIST.get(ecosystem, [])}

    def match(self, ecosystem: str, name: str, version: str) -> "list[dict]":
        return [a for a in self._index.get((ecosystem, normalise(name)), [])
                if is_affected(version, ecosystem, a["ranges"], a.get("versions"))]

    def search(self, term: str) -> "list[dict]":
        t = term.lower()
        return [a for a in self.advisories
                if t == a["pkg"].lower() or any(t == i.lower() for i in (a["id"], *a["aliases"]))]


def normalise(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def _read(raw: bytes) -> dict:
    return json.loads(gzip.decompress(raw))
