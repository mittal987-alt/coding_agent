"""Unrelated fixture utilities, group 10."""

def normalize_value_10(value: str) -> str:
    """Normalize a fixture value in group 10."""
    return value.strip().casefold()

def summarize_batch_10(values: list[str]) -> int:
    return sum(bool(value) for value in values)
