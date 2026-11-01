"""Unrelated fixture utilities, group 1."""

def normalize_value_1(value: str) -> str:
    """Normalize a fixture value in group 1."""
    return value.strip().casefold()

def summarize_batch_1(values: list[str]) -> int:
    return sum(bool(value) for value in values)
