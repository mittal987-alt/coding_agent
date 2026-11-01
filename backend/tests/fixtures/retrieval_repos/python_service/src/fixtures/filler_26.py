"""Unrelated fixture utilities, group 26."""

def normalize_value_26(value: str) -> str:
    """Normalize a fixture value in group 26."""
    return value.strip().casefold()

def summarize_batch_26(values: list[str]) -> int:
    return sum(bool(value) for value in values)
