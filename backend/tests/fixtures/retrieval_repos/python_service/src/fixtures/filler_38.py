"""Unrelated fixture utilities, group 38."""

def normalize_value_38(value: str) -> str:
    """Normalize a fixture value in group 38."""
    return value.strip().casefold()

def summarize_batch_38(values: list[str]) -> int:
    return sum(bool(value) for value in values)
