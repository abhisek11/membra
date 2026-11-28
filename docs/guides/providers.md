# Models and SDKs

`protect(client, guard=None, approver=None, provider="")` returns a proxy that behaves like
your client but inspects every request, response and model-proposed tool call.

```python
from membra import Guard, Policy, protect, MembraBlocked

guard = Guard(Policy(mode="enforce"))
```

| SDK | Wrap | Guarded methods |
|---|---|---|
| `openai` | `protect(OpenAI(), guard)` (or `AsyncOpenAI`) | `chat.completions.create/parse`, `responses.create/parse`, `completions.create`, `embeddings.create` |
| `anthropic` | `protect(Anthropic(), guard)` | `messages.create/parse`, `beta.messages.create/parse` |
| `google-genai` | `protect(genai.Client(), guard)` | `models.generate_content[_stream]`, and the `aio` variants |
| `litellm` | `llm = protect(litellm, guard)` | `completion`, `acompletion`, `responses`, `text_completion`, `embedding` and async forms |

## OpenAI-compatible providers

Anything that speaks the OpenAI API works by setting `base_url`
(see [`examples/openai_compatible.py`](../../examples/openai_compatible.py)):
Mistral, Groq, xAI (Grok), DeepSeek, Together, OpenRouter, Ollama, vLLM, LM Studio, Azure OpenAI.

## Behaviour

- Blocked content raises `MembraBlocked`; `.decision` explains why.
- `ask` verdicts call `approver(decision)`; without an approver they raise.
- Secrets and PII are redacted in a copy. Your objects are not modified.
- System/developer messages and earlier assistant turns are not scanned.
- **Streaming is buffered**: chunks are collected, inspected as a whole, then replayed, so
  you lose incremental display. If a stream needs redaction it is refused.
- Methods Membra cannot inspect (`messages.stream`, `with_raw_response`, `chats`,
  realtime, assistants, response retrieval, message batches) raise `MembraError` instead of
  bypassing. OpenAI file and batch uploads are not inspected.
  Other non-generation methods (files, models...) pass through uninspected.
- Images, audio and documents other than plain text are not inspected.
