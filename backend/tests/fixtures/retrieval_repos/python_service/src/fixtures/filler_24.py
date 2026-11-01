"""Unrelated fixture utilities, group 24."""

def normalize_value_24(value: str) -> str:
    """Normalize a fixture value in group 24."""
    return value.strip().casefold()

def summarize_batch_24(values: list[str]) -> int:
    return sum(bool(value) for value in values)
