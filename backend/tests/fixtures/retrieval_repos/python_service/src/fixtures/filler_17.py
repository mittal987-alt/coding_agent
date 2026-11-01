"""Unrelated fixture utilities, group 17."""

def normalize_value_17(value: str) -> str:
    """Normalize a fixture value in group 17."""
    return value.strip().casefold()

def summarize_batch_17(values: list[str]) -> int:
    return sum(bool(value) for value in values)
