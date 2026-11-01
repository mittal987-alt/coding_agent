"""Unrelated fixture utilities, group 11."""

def normalize_value_11(value: str) -> str:
    """Normalize a fixture value in group 11."""
    return value.strip().casefold()

def summarize_batch_11(values: list[str]) -> int:
    return sum(bool(value) for value in values)
