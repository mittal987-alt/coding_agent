"""Unrelated fixture utilities, group 5."""

def normalize_value_5(value: str) -> str:
    """Normalize a fixture value in group 5."""
    return value.strip().casefold()

def summarize_batch_5(values: list[str]) -> int:
    return sum(bool(value) for value in values)
