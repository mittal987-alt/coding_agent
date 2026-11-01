"""Unrelated fixture utilities, group 6."""

def normalize_value_6(value: str) -> str:
    """Normalize a fixture value in group 6."""
    return value.strip().casefold()

def summarize_batch_6(values: list[str]) -> int:
    return sum(bool(value) for value in values)
