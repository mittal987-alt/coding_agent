"""Unrelated fixture utilities, group 4."""

def normalize_value_4(value: str) -> str:
    """Normalize a fixture value in group 4."""
    return value.strip().casefold()

def summarize_batch_4(values: list[str]) -> int:
    return sum(bool(value) for value in values)
