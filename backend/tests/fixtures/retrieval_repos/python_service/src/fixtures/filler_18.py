"""Unrelated fixture utilities, group 18."""

def normalize_value_18(value: str) -> str:
    """Normalize a fixture value in group 18."""
    return value.strip().casefold()

def summarize_batch_18(values: list[str]) -> int:
    return sum(bool(value) for value in values)
