"""Unrelated fixture utilities, group 20."""

def normalize_value_20(value: str) -> str:
    """Normalize a fixture value in group 20."""
    return value.strip().casefold()

def summarize_batch_20(values: list[str]) -> int:
    return sum(bool(value) for value in values)
