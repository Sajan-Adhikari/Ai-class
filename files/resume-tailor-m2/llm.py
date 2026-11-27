"""Shared helpers: paths, model settings, and one chat call to any model on Groq or OpenRouter."""
import functools
import json
import os
import time

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

ROOT = os.path.dirname(os.path.abspath(__file__))

# The tailor model is a setting (TAILOR_MODEL in .env or the app's picker), never hard-coded.
DEFAULT_MODEL = os.getenv("TAILOR_MODEL", "openai/gpt-oss-20b")
# For reasoning models (e.g. gpt-oss): low / medium / high. Unset = provider default.
REASONING_EFFORT = os.getenv("TAILOR_REASONING_EFFORT")


def prompt_blocks(resume_text, job_description):
    return f"<resume>\n{resume_text}\n</resume>\n\n<job>\n{job_description}\n</job>"


# Any OpenAI-compatible API works. LLM_PROVIDER in .env is the default provider;
# models ending in ":free" are OpenRouter's free variants and always go to OpenRouter,
# so the tailor and the judge can run on different providers in one eval.
PROVIDERS = {  # name: (base URL, env var holding the key)
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
}
PROVIDER = os.getenv("LLM_PROVIDER", "openrouter").lower()


def provider_for(model):
    return "openrouter" if model.endswith(":free") else PROVIDER


@functools.cache
def _client(provider):
    if provider not in PROVIDERS:
        raise SystemExit(f"Unknown LLM_PROVIDER '{provider}'. Use one of: {', '.join(PROVIDERS)}")
    base_url, key_var = PROVIDERS[provider]
    if not os.getenv(key_var):
        raise SystemExit(f"Set {key_var} in .env (provider {provider}).")
    # The SDK retries rate limits, timeouts and 5xx with backoff; auth/bad-request errors fail fast.
    return OpenAI(base_url=base_url, api_key=os.environ[key_var], max_retries=6)


def chat(model, system, user, temperature=0.0, max_tokens=4000, **extra):
    """Returns (text, meta). meta = latency_s, input_tokens, output_tokens, error.
    extra = additional API parameters, e.g. reasoning_effort="low"."""
    start = time.perf_counter()
    try:
        resp = _client(provider_for(model)).chat.completions.create(
            model=model, temperature=temperature, max_tokens=max_tokens,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            **extra,
        )
    except Exception as e:
        return "", {"latency_s": None, "input_tokens": 0, "output_tokens": 0,
                    "error": f"API error: {e}"}
    usage = resp.usage
    return resp.choices[0].message.content or "", {
        "latency_s": time.perf_counter() - start,
        "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
        "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
        "error": None}


def parse_json(text):
    """Pull the first {...} object out of a model reply."""
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


def ask_json(model, system, user, parse, error_label="Bad JSON", **kw):
    """chat() + parse_json() + parse(data) -> dict of fields.
    Returns (meta, fields); a bad reply sets meta["error"] instead (not retried)."""
    raw, meta = chat(model, system, user, **kw)
    meta["raw"] = raw
    if meta["error"]:
        return meta, {}
    try:
        return meta, parse(parse_json(raw))
    except Exception as e:
        meta["error"] = f"{error_label}: {e}"
        return meta, {}
