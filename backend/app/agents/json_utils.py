from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel

ModelT = TypeVar("ModelT", bound=BaseModel)


def parse_json_response(text: str, model: type[ModelT] | None = None) -> dict | ModelT:
    """Parse JSON returned directly, in Markdown fences, or surrounded by prose."""
    candidate = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, re.IGNORECASE | re.DOTALL)
    if fenced:
        candidate = fenced.group(1).strip()

    start = candidate.find("{")
    end = candidate.rfind("}")
    if start >= 0 and end > start:
        candidate = candidate[start : end + 1]

    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON response: {exc.msg} at position {exc.pos}") from exc
    if not isinstance(data, dict):
        raise ValueError("JSON response must be an object.")
    return model.model_validate(data) if model is not None else data
