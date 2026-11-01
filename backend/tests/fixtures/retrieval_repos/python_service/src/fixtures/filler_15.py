"""Unrelated fixture utilities, group 15."""

def normalize_value_15(value: str) -> str:
    """Normalize a fixture value in group 15."""
    return value.strip().casefold()

def summarize_batch_15(values: list[str]) -> int:
    return sum(bool(value) for value in values)
