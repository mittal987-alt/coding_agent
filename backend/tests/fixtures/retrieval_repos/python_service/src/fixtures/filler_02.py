"""Unrelated fixture utilities, group 2."""

def normalize_value_2(value: str) -> str:
    """Normalize a fixture value in group 2."""
    return value.strip().casefold()

def summarize_batch_2(values: list[str]) -> int:
    return sum(bool(value) for value in values)
