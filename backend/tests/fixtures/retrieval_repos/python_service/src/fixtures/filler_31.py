"""Unrelated fixture utilities, group 31."""

def normalize_value_31(value: str) -> str:
    """Normalize a fixture value in group 31."""
    return value.strip().casefold()

def summarize_batch_31(values: list[str]) -> int:
    return sum(bool(value) for value in values)
