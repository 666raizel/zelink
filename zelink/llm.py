from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

DEFAULT_FALLBACKS = [
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-3.1-flash-lite",
]

_PREFERRED_MODEL: str | None = None


def get_model_chain() -> list[str]:
    load_dotenv(Path.cwd() / ".env", override=True)
    primary = os.getenv("GEMINI_MODEL", "").strip()
    extra = [
        m.strip()
        for m in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",")
        if m.strip()
    ]
    chain: list[str] = []
    for m in [primary, *extra, *DEFAULT_FALLBACKS]:
        if m and m not in chain:
            chain.append(m)

    if _PREFERRED_MODEL and _PREFERRED_MODEL in chain:
        chain.remove(_PREFERRED_MODEL)
        chain.insert(0, _PREFERRED_MODEL)
    return chain


def _parse_json_text(text: str) -> Any:
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Empty response text from model")
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def generate_json_with_fallback(
    contents: Any,
    temperature: float = 0.25,
    timeout_ms: int = 90_000,
) -> tuple[Any, str]:
    global _PREFERRED_MODEL

    load_dotenv(Path.cwd() / ".env", override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing in .env")

    try:
        http_opts = types.HttpOptions(
            timeout=timeout_ms,
            retry_options=types.HttpRetryOptions(attempts=1),
        )
    except Exception:
        http_opts = types.HttpOptions(timeout=timeout_ms)

    client = genai.Client(api_key=api_key, http_options=http_opts)
    models = get_model_chain()
    last_err: Exception | None = None

    for idx, model in enumerate(models):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=temperature,
                ),
            )
            parsed = _parse_json_text(resp.text)
            _PREFERRED_MODEL = model
            return parsed, model
        except (errors.ClientError, errors.ServerError) as exc:
            code = getattr(exc, "code", None)
            last_err = exc
            if code in (401, 403):
                raise
            if model == _PREFERRED_MODEL:
                _PREFERRED_MODEL = None
            print(f"  [fallback] {model} gagal ({code}), pindah ke model berikutnya...")
            if idx + 1 < len(models):
                time.sleep(0.5)
        except (json.JSONDecodeError, ValueError) as exc:
            last_err = exc
            if model == _PREFERRED_MODEL:
                _PREFERRED_MODEL = None
            print(f"  [fallback] {model} balikan JSON tidak valid, pindah ke model berikutnya...")
            if idx + 1 < len(models):
                time.sleep(0.5)
        except Exception as exc:
            last_err = exc
            if model == _PREFERRED_MODEL:
                _PREFERRED_MODEL = None
            print(f"  [fallback] {model} error ({type(exc).__name__}), pindah ke model berikutnya...")
            if idx + 1 < len(models):
                time.sleep(0.5)

    raise RuntimeError(f"Semua model gagal ({', '.join(models)}). Error terakhir: {last_err}")
