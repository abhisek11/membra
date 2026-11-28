"""Guard any OpenAI-compatible provider.

    PROVIDER=groq GROQ_API_KEY=... MODEL=... python examples/openai_compatible.py "hello"
"""
import os
import sys

from openai import OpenAI

from membra import MembraBlocked, protect

BASE_URLS = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "mistral": ("https://api.mistral.ai/v1", "MISTRAL_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "ollama": ("http://localhost:11434/v1", "OLLAMA_API_KEY"),
}

base_url, key_name = BASE_URLS[os.environ.get("PROVIDER", "openai")]
client = protect(OpenAI(base_url=base_url, api_key=os.environ.get(key_name, "unused")))
prompt = " ".join(sys.argv[1:]) or "Say hello"
try:
    reply = client.chat.completions.create(
        model=os.environ["MODEL"], messages=[{"role": "user", "content": prompt}])
    print(reply.choices[0].message.content)
except MembraBlocked as blocked:
    print(blocked)
