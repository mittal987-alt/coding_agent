"""Unrelated fixture utilities, group 8."""

def normalize_value_8(value: str) -> str:
    """Normalize a fixture value in group 8."""
    return value.strip().casefold()

def summarize_batch_8(values: list[str]) -> int:
    return sum(bool(value) for value in values)
