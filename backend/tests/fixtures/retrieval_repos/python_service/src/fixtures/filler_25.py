"""Unrelated fixture utilities, group 25."""

def normalize_value_25(value: str) -> str:
    """Normalize a fixture value in group 25."""
    return value.strip().casefold()

def summarize_batch_25(values: list[str]) -> int:
    return sum(bool(value) for value in values)
