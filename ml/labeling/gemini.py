"""Gemini REST requests and API credentials for labeling."""

import csv
import json
import re
import sys
from collections import deque
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen


MODEL = "gemini-3.5-flash"
FLASH_LITE_MODEL = "gemini-3.5-flash-lite"
PROXY_BASE = "http://127.0.0.1:8787/v1beta"
DIRECT_BASE = "https://generativelanguage.googleapis.com/v1beta"
DIRECT_URL = f"{DIRECT_BASE}/models/{MODEL}:generateContent"
KEY_PATTERN = re.compile(r"AIza[A-Za-z0-9_-]{35}|AQ\.[A-Za-z0-9_-]{30,100}")


class GeminiError(RuntimeError):
    def __init__(self, message, *, rotate_key=False, status=None, retry_after=0,
                 daily_quota=False, zero_quota=False, connection_error=False):
        super().__init__(message)
        self.rotate_key = rotate_key
        self.status = status
        self.retry_after = retry_after
        self.daily_quota = daily_quota
        self.zero_quota = zero_quota
        self.connection_error = connection_error


def load_keys(path):
    """Read only Google keys from the api_key column; ignore pasted noise."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if "api_key" not in (reader.fieldnames or ()):
            raise ValueError(f"{path}: expected an api_key column")
        values = ((row.get("api_key") or "").strip() for row in reader)
        keys = list(dict.fromkeys(key for key in values if KEY_PATTERN.fullmatch(key)))
    if not keys:
        raise ValueError(f"{path}: no Google API keys found in the api_key column")
    return keys


def api_error(status_code, body, retry_header=""):
    if not isinstance(status_code, int):
        status_code = 500
    error = body.get("error") if isinstance(body, dict) else None
    details = error.get("details", []) if isinstance(error, dict) else []
    details = [item for item in details if isinstance(item, dict)] if isinstance(details, list) else []
    key_error = any(
        str(detail.get("reason", "")).startswith("API_KEY_") for detail in details
    )
    retry_after = int(retry_header) if retry_header.isdecimal() else 0
    daily_quota = False
    zero_quota = False
    for detail in details:
        metadata = detail.get("metadata")
        if isinstance(metadata, dict):
            zero_quota |= str(metadata.get("quota_limit_value")) == "0"
            daily_quota |= "perday" in str(metadata.get("quota_limit", "")).casefold()
        delay = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail.get("retryDelay", "")))
        if delay:
            retry_after = max(retry_after, float(delay[1]))
        violations = detail.get("violations")
        if isinstance(violations, list):
            for violation in violations:
                if isinstance(violation, dict):
                    daily_quota |= "perday" in str(violation.get("quotaId", "")).casefold()
                    zero_quota |= str(violation.get("quotaValue")) == "0"
    # Error bodies are not printed: some providers echo parts of the request.
    return GeminiError(
        f"Gemini returned HTTP {status_code}.",
        rotate_key=key_error or status_code in (401, 403, 429),
        status=status_code,
        retry_after=retry_after,
        daily_quota=daily_quota,
        zero_quota=zero_quota,
    )


def request_text(url, payload, api_key):
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if api_key is not None:
        request.add_unredirected_header("x-goog-api-key", api_key)

    try:
        with urlopen(request, timeout=120) as response:
            body = json.load(response)
    except HTTPError as error:
        retry_header = error.headers.get("Retry-After", "") if error.headers is not None else ""
        with error:
            try:
                body = json.load(error)
            except ValueError:
                body = None
        raise api_error(error.code, body, retry_header) from None
    except (OSError, HTTPException) as error:
        raise GeminiError(
            f"Gemini connection failed ({type(error).__name__}).", connection_error=True
        ) from None
    except ValueError:
        raise GeminiError("Gemini returned a non-JSON response.") from None

    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        raise api_error(body["error"].get("code", 500), body)
    try:
        candidate = body["candidates"][0]
    except (IndexError, KeyError, TypeError):
        raise GeminiError("Gemini returned no answer candidate.") from None
    if not isinstance(candidate, dict):
        raise GeminiError("Gemini returned an invalid answer candidate.")
    finish_reason = candidate.get("finishReason")
    if finish_reason == "MAX_TOKENS":
        raise GeminiError("Gemini hit its output token limit. Resume with --batch-size 1.")
    if finish_reason not in (None, "STOP"):
        raise GeminiError("Gemini stopped without completing this batch.")
    content = candidate.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise GeminiError("Gemini returned an invalid answer candidate.")
    text = "".join(
        part["text"] for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought")
    ).strip()
    if not text:
        raise GeminiError("Gemini returned no answer text.")
    return text


class GeminiClient:
    def __init__(self, keys=None):
        self.url = DIRECT_URL if keys else f"{PROXY_BASE}/models/{MODEL}:generateContent"
        self.keys = deque(keys or [None])

    def generate(self, payload):
        for _ in range(len(self.keys)):
            key = self.keys[0]
            self.keys.rotate(-1)
            try:
                return request_text(self.url, payload, key)
            except GeminiError as error:
                if key is None or not error.rotate_key:
                    raise
                # The rejected key was moved to the end above. Skip it for this run.
                self.keys.pop()
                print(f"{error} Skipping this key for the run; {len(self.keys)} remaining.", file=sys.stderr)
        raise GeminiError("No configured Gemini key could serve the batch. Saved batches can be resumed.")
