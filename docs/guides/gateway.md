# HTTP gateway

For any language, or apps you cannot modify beyond a base URL.

```bash
membra gateway --port 8100
```

| Client setting | Value |
|---|---|
| OpenAI SDKs `OPENAI_BASE_URL` | `http://127.0.0.1:8100/v1` |
| Anthropic SDKs / Claude Code `ANTHROPIC_BASE_URL` | `http://127.0.0.1:8100` |
| Gemini REST base URL | `http://127.0.0.1:8100` |

Another OpenAI-compatible upstream:

```bash
membra gateway --openai-upstream https://api.groq.com/openai/v1
```

**Coding agents:** prefer [hooks](agent-clis.md). They resend long histories and large tool
descriptions, which can trigger false positives at the gateway, and one blocked item in the
history keeps the conversation blocked. If you do proxy them, start with
`mode = "monitor"`.

## Endpoints

`/v1/chat/completions`, `/v1/responses`, `/v1/completions`, `/v1/embeddings`, `/v1/messages`,
`/v1/messages/count_tokens`, Gemini `:generateContent`, `:streamGenerateContent`,
`:countTokens`, and model listing. **Everything else returns 404** so nothing passes uninspected.

A blocked request returns HTTP 403 with `error.type = "membra_blocked"`.
Streams are buffered and inspected before any of it is sent on.

## Check API

```bash
curl -s localhost:8100/membra/v1/check \
  -d '{"stage":"tool_call","tool":"shell","args":{"command":"rm -rf /"}}'
```

Stages: `input`, `output`, `tool_call`, `tool_result`, `tool_definition`.

## Security

- Listens on loopback. Binding elsewhere requires `MEMBRA_GATEWAY_TOKEN`; callers then send
  `X-Membra-Key`. There is no TLS: put a reverse proxy in front for remote use.
- Browser requests (with an `Origin` header) and foreign `Host` headers are refused.
- API keys are forwarded, never logged. Redirects are not followed.
- The standard-library server suits local and team use; it has not been load tested.
