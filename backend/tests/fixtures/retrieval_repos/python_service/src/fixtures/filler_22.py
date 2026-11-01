"""Unrelated fixture utilities, group 22."""

def normalize_value_22(value: str) -> str:
    """Normalize a fixture value in group 22."""
    return value.strip().casefold()

def summarize_batch_22(values: list[str]) -> int:
    return sum(bool(value) for value in values)
