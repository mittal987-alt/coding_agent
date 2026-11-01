"""Unrelated fixture utilities, group 12."""

def normalize_value_12(value: str) -> str:
    """Normalize a fixture value in group 12."""
    return value.strip().casefold()

def summarize_batch_12(values: list[str]) -> int:
    return sum(bool(value) for value in values)
