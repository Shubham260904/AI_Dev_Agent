import json
import re
from typing import Any, Dict


def extract_json_object(response_text: str) -> Dict[str, Any]:
    """
    Extracts the first valid JSON object from an LLM response.

    Local reasoning models may wrap JSON in markdown, prose, or <think> tags.
    Handles unescaped control characters (strict=False), markdown fences,
    and truncated JSON repair.
    """
    text = _strip_reasoning_blocks(response_text or "").strip()
    if not text:
        raise ValueError("Empty response text")

    # 1. Try decoder with strict=False (allows unescaped newlines/tabs inside strings)
    decoder = json.JSONDecoder(strict=False)

    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(text[index:])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    # 2. Try markdown fence extraction
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1), strict=False)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    # 3. Try parsing text between outermost braces
    start_idx = text.find("{")
    end_idx = text.rfind("}")
    if start_idx != -1 and end_idx > start_idx:
        try:
            parsed = json.loads(text[start_idx : end_idx + 1], strict=False)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    # 4. Try repairing truncated JSON object
    if start_idx != -1:
        try:
            repaired = _repair_truncated_json(text[start_idx:])
            parsed = json.loads(repaired, strict=False)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    raise ValueError(
        f"Could not parse JSON from LLM response. First 500 chars:\n"
        f"{text[:500]}"
    )


def _strip_reasoning_blocks(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL)


def _repair_truncated_json(json_str: str) -> str:
    """Auto-closes unclosed strings and braces in truncated JSON."""
    s = json_str.strip()
    in_string = False
    escape = False
    for char in s:
        if escape:
            escape = False
        elif char == '\\':
            escape = True
        elif char == '"':
            in_string = not in_string

    if in_string:
        # Escape any trailing unescaped double quotes before closing the string
        if s.endswith('"') and not s.endswith('\\"'):
            s = s[:-1] + '\\"'
        s += '"'

    open_braces = s.count("{") - s.count("}")
    open_brackets = s.count("[") - s.count("]")
    s += "]" * max(0, open_brackets)
    s += "}" * max(0, open_braces)
    return s
