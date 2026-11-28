"""``protect(client)``: guard an LLM SDK client without changing how you use it.

Supported: ``openai`` (and every OpenAI-compatible endpoint -- Mistral, Groq,
xAI, DeepSeek, Together, OpenRouter, Ollama, vLLM, Azure...), ``anthropic``,
``google-genai`` and the ``litellm`` module.

Generation methods that Membra cannot inspect raise :class:`MembraError` rather
than silently bypassing the guard.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any

from ..engine import Guard
from ..models import MembraBlocked, MembraError
from .formats import assemble_stream
from .pipeline import Approver, inspect_request, inspect_response

__all__ = ["protect", "inspect_request", "inspect_response"]


@dataclass(frozen=True)
class Profile:
    guarded: "dict[str, str]"                   # dotted method -> format
    blocked: "tuple[str, ...]" = ()             # dotted prefixes that bypass inspection
    request_keys: "tuple[str, ...]" = ()
    stream_methods: "tuple[str, ...]" = field(default=())  # always streaming


PROFILES: "dict[str, Profile]" = {
    "openai": Profile(
        guarded={"chat.completions.create": "openai_chat", "chat.completions.parse": "openai_chat",
                 "responses.create": "openai_responses", "responses.parse": "openai_responses",
                 "completions.create": "openai_completions", "embeddings.create": "openai_embeddings"},
        blocked=("chat.completions.stream", "chat.completions.retrieve", "responses.stream", "responses.connect",
                 "responses.retrieve", "responses.compact", "responses.input_tokens", "conversations",
                 "beta.chat", "beta.threads", "beta.responses", "beta.realtime", "realtime"),
        request_keys=("messages", "input", "prompt", "tools"),
    ),
    "anthropic": Profile(
        guarded={"messages.create": "anthropic", "messages.parse": "anthropic",
                 "beta.messages.create": "anthropic", "beta.messages.parse": "anthropic",
                 "messages.count_tokens": "anthropic", "beta.messages.count_tokens": "anthropic"},
        blocked=("messages.stream", "messages.batches", "beta.messages.stream", "beta.messages.batches",
                 "beta.messages.tool_runner", "beta.sessions", "completions"),
        request_keys=("messages", "tools"),
    ),
    "gemini": Profile(
        guarded={"models.generate_content": "gemini", "models.generate_content_stream": "gemini",
                 "aio.models.generate_content": "gemini", "aio.models.generate_content_stream": "gemini",
                 "models.count_tokens": "gemini", "aio.models.count_tokens": "gemini",
                 "models.embed_content": "gemini", "aio.models.embed_content": "gemini"},
        blocked=("chats", "aio.chats", "live", "aio.live", "interactions", "aio.interactions"),
        request_keys=("contents", "config"),
        stream_methods=("models.generate_content_stream", "aio.models.generate_content_stream"),
    ),
    "litellm": Profile(
        guarded={"completion": "openai_chat", "acompletion": "openai_chat",
                 "responses": "openai_responses", "aresponses": "openai_responses",
                 "text_completion": "openai_completions", "atext_completion": "openai_completions",
                 "embedding": "openai_embeddings", "aembedding": "openai_embeddings"},
        blocked=("batch_completion", "completion_with_retries", "acompletion_with_retries",
                 "anthropic_messages"),
        request_keys=("messages", "input", "prompt", "tools"),
    ),
}


def detect(client: Any) -> str:
    module = getattr(client, "__name__", "") if inspect.ismodule(client) else type(client).__module__
    if module == "litellm":
        return "litellm"
    for prefix, name in (("openai", "openai"), ("anthropic", "anthropic"), ("google.genai", "gemini")):
        if module == prefix or module.startswith(prefix + "."):
            return name
    # Duck typing, for compatible clients and test doubles.
    if hasattr(getattr(client, "chat", None), "completions"):
        return "openai"
    if hasattr(getattr(client, "messages", None), "create"):
        return "anthropic"
    if hasattr(getattr(client, "models", None), "generate_content"):
        return "gemini"
    raise MembraError(f"cannot tell which SDK {type(client).__name__!r} belongs to; pass provider=")


def protect(client: Any, guard: "Guard | None" = None, *, provider: str = "",
            approver: "Approver | None" = None, check_tool_calls: bool = True) -> Any:
    """Return a guarded proxy of ``client``.

    ``approver(decision) -> bool`` is consulted for ``ask`` verdicts; without one
    they are refused. Streaming responses are buffered, inspected, then replayed.

    By default a dangerous tool call proposed by the model raises. Agents that
    guard the tools themselves (``guard_tool``, middleware) can pass
    ``check_tool_calls=False`` so the model receives a refusal and can carry on.
    Only do that when every tool really is guarded.
    """
    name = provider or detect(client)
    if name not in PROFILES:
        raise MembraError(f"unknown provider {name!r}; expected one of {', '.join(PROFILES)}")
    session = _Session(guard or Guard(), PROFILES[name], approver, check_tool_calls)
    return _Proxy(client, session, "")


@dataclass
class _Session:
    guard: Guard
    profile: Profile
    approver: "Approver | None"
    check_tool_calls: bool = True


class _Proxy:
    __slots__ = ("_target", "_session", "_prefix")

    def __init__(self, target: Any, session: _Session, prefix: str):
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_prefix", prefix)

    def __getattr__(self, name: str) -> Any:
        target, session = self._target, self._session
        dotted = f"{self._prefix}{name}"
        profile = session.profile
        if name in ("with_raw_response", "with_streaming_response"):
            raise MembraError(f"{dotted} bypasses inspection and is not supported on a protected client")
        if any(dotted == b or dotted.startswith(b + ".") for b in profile.blocked):
            raise MembraError(f"{dotted} is not inspected by Membra; use a create method "
                              "(with stream=True for streaming)")
        value = getattr(target, name)
        if dotted in profile.guarded:
            return _guarded(value, session, dotted, profile.guarded[dotted])
        if any(k.startswith(dotted + ".") for k in (*profile.guarded, *profile.blocked)):
            return _Proxy(value, session, dotted + ".")
        if not self._prefix and name in ("with_options", "copy"):
            def clone(*args, **kwargs):
                return _Proxy(value(*args, **kwargs), session, "")
            return clone
        return value

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._target, name, value)

    def __enter__(self):
        self._target.__enter__()
        return self

    def __exit__(self, *exc):
        return self._target.__exit__(*exc)

    async def __aenter__(self):
        await self._target.__aenter__()
        return self

    async def __aexit__(self, *exc):
        return await self._target.__aexit__(*exc)

    def __repr__(self) -> str:
        return f"<Membra protected {self._target!r}>"


def to_plain(value: Any) -> Any:
    """Convert SDK models inside request data to dicts, without mutating them."""
    if isinstance(value, (str, bytes, bytearray, int, float, bool, type(None), type)):
        return value
    if isinstance(value, dict):
        return {k: to_plain(v) for k, v in value.items()}
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return to_plain(dump(exclude_none=True))
    if isinstance(value, (list, tuple)) or inspect.isgenerator(value):
        return [to_plain(v) for v in value]
    return value


def _prepare(session: _Session, fmt: str, args: tuple, kwargs: dict) -> dict:
    if args:
        # litellm.completion(model, messages) is the only common positional form.
        names = ("model", "messages") if session.profile is PROFILES["litellm"] else ()
        if len(args) > len(names):
            raise MembraError("pass arguments by keyword so Membra can inspect them")
        kwargs = {**dict(zip(names, args, strict=False)), **kwargs}
    # Materialise one-shot iterables so that inspecting does not consume them.
    kwargs = {k: list(v) if inspect.isgenerator(v) else v for k, v in kwargs.items()}
    view = {}
    for key in session.profile.request_keys:
        if kwargs.get(key) is None:
            continue
        if key == "config":
            config = kwargs[key]
            tools = config.get("tools") if isinstance(config, dict) else getattr(config, "tools", None)
            view["config"] = {"tools": to_plain([t for t in tools or [] if not callable(t)])}
        else:
            view[key] = to_plain(kwargs[key])
    if kwargs.get("extra_body"):
        raise_on = {"messages", "input", "prompt", "contents", "tools"} & set(kwargs["extra_body"])
        if raise_on:
            raise MembraError(f"extra_body may not override inspected fields: {', '.join(sorted(raise_on))}")
    modified, _ = inspect_request(session.guard, fmt, view, session.approver)
    if modified:
        kwargs.update({k: v for k, v in view.items() if k != "config"})
    return kwargs


def _guarded(method, session: _Session, dotted: str, fmt: str):
    def call(*args, **kwargs):
        kwargs = _prepare(session, fmt, args, kwargs)
        streaming = bool(kwargs.get("stream")) or dotted in session.profile.stream_methods
        result = method(**kwargs)
        if inspect.isawaitable(result):
            return _finish_async(result, session, fmt, streaming)
        return _finish(result, session, fmt, streaming)

    if inspect.iscoroutinefunction(method):
        async def async_call(*args, **kwargs):
            return await call(*args, **kwargs)
        return async_call
    return call


def _finish(result, session: _Session, fmt: str, streaming: bool):
    if streaming:
        return _ReplayStream(_check_chunks(list(result), session, fmt))
    inspect_response(session.guard, fmt, to_plain(result), result, session.approver, session.check_tool_calls)
    return result


async def _finish_async(awaitable, session: _Session, fmt: str, streaming: bool):
    result = await awaitable
    if streaming:
        return _ReplayStream(_check_chunks([c async for c in result], session, fmt))
    return _finish(result, session, fmt, False)


def _check_chunks(chunks: list, session: _Session, fmt: str) -> list:
    view = assemble_stream(fmt, [to_plain(c) for c in chunks])
    modified, decisions = inspect_response(session.guard, fmt, view, None, session.approver,
                                           session.check_tool_calls)
    if modified:
        # Already-split chunks cannot be rewritten safely, so refuse instead.
        raise MembraBlocked(next(d for d in decisions if d.redacted))
    return chunks


class _ReplayStream:
    """Replays inspected chunks; usable with ``for`` and ``async for``."""

    def __init__(self, chunks: list):
        self._chunks = chunks
        self._iter = iter(chunks)

    def __iter__(self):
        return self._iter

    def __next__(self):
        return next(self._iter)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration from None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None
