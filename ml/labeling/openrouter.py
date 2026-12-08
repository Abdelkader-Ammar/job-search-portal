"""OpenRouter chat-completions client for Nemotron labeling workers."""

import csv
import json
import re
from http.client import HTTPException
from time import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .gemini import GeminiError
from .suggest import CATEGORY_GUIDE, RUBRIC, make_payload, validate_suggestions


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
NEMOTRON_MODEL = "nvidia/nemotron-3.5-super-vl:free"
OPENROUTER_KEY_PATTERN = re.compile(r"sk-or-v1-[0-9a-f]{64}")

_ENVELOPE_RUBRIC = RUBRIC.replace(
    "Réponds uniquement avec un tableau JSON contenant un objet par offre :",
    "Réponds uniquement avec un objet JSON dont le champ offers est un tableau contenant un objet par offre :",
)
_ITEM_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["id", "category", "reason"],
    "properties": {
        "id": {"type": "string"},
        "category": {"type": ["string", "null"], "enum": [*CATEGORY_GUIDE, None]},
        "reason": {"type": "string"},
    },
}
_RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["offers"],
    "properties": {"offers": {"type": "array", "items": _ITEM_SCHEMA}},
}


def load_openrouter_keys(path):
    """Read distinct OpenRouter keys from the api_key column."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if "api_key" not in (reader.fieldnames or ()):
            raise ValueError(f"{path}: expected an api_key column")
        values = ((row.get("api_key") or "").strip() for row in reader)
        keys = list(dict.fromkeys(key for key in values if OPENROUTER_KEY_PATTERN.fullmatch(key)))
    if not keys:
        raise ValueError(f"{path}: no OpenRouter API keys found in the api_key column")
    return keys


def make_openrouter_payload(offers, model=NEMOTRON_MODEL, reasoning_effort="xhigh"):
    offer_text = make_payload(offers)["contents"][0]["parts"][0]["text"]
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": _ENVELOPE_RUBRIC},
            {"role": "user", "content": offer_text},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "offer_labels", "strict": True, "schema": _RESPONSE_SCHEMA},
        },
        "reasoning": {"effort": reasoning_effort},
        "max_tokens": 16384,
        "stream": False,
    }


def _openrouter_error(status_code, body, headers=None):
    if not isinstance(status_code, int):
        status_code = 500
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code", status_code) if isinstance(error, dict) else status_code
    if not isinstance(code, int):
        code = status_code

    retry_after = 0
    if headers is not None:
        retry_hdr = headers.get("Retry-After", "")
        if retry_hdr.isdecimal():
            retry_after = int(retry_hdr)
        reset_hdr = headers.get("X-RateLimit-Reset", "")
        if reset_hdr.isdecimal():
            retry_after = max(retry_after, max(0.0, int(reset_hdr) / 1000.0 - time()))

    daily_quota = False
    if code == 429 and headers is not None:
        remaining = headers.get("X-RateLimit-Remaining", "")
        if remaining == "0" and retry_after > 3600:
            daily_quota = True

    return GeminiError(
        f"OpenRouter returned HTTP {code}.",
        rotate_key=code in (401, 402, 403, 429),
        status=code,
        retry_after=retry_after,
        daily_quota=daily_quota,
    )


def request_openrouter_text(payload, api_key):
    request = Request(
        OPENROUTER_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request.add_unredirected_header("Authorization", f"Bearer {api_key}")

    try:
        with urlopen(request, timeout=120) as response:
            headers = response.headers
            body = json.load(response)
    except HTTPError as error:
        headers = error.headers
        with error:
            try:
                body = json.load(error)
            except ValueError:
                body = None
        raise _openrouter_error(error.code, body, headers) from None
    except (OSError, HTTPException) as error:
        raise GeminiError(
            f"OpenRouter connection failed ({type(error).__name__}).", connection_error=True
        ) from None
    except ValueError:
        raise GeminiError("OpenRouter returned a non-JSON response.") from None

    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        raise _openrouter_error(body["error"].get("code", 500), body, headers)

    try:
        choice = body["choices"][0]
        finish_reason = choice.get("finish_reason")
        content = choice["message"]["content"]
    except (IndexError, KeyError, TypeError):
        raise GeminiError("OpenRouter returned no answer candidate.") from None

    if finish_reason == "length":
        raise GeminiError("OpenRouter hit its output token limit. Try a smaller batch.")
    if finish_reason not in (None, "stop"):
        raise GeminiError("OpenRouter stopped without completing this batch.")
    if not isinstance(content, str) or not content.strip():
        raise GeminiError("OpenRouter returned no answer text.")

    try:
        wrapper = json.loads(content)
        offers = wrapper["offers"]
    except (ValueError, TypeError, KeyError):
        raise GeminiError("OpenRouter's answer is not valid JSON.") from None
    return json.dumps(offers, ensure_ascii=False)


def classify_openrouter_batch(api_key, batch, model=NEMOTRON_MODEL, reasoning_effort="xhigh"):
    payload = make_openrouter_payload(batch, model=model, reasoning_effort=reasoning_effort)
    text = request_openrouter_text(payload, api_key)
    return validate_suggestions(text, batch)
