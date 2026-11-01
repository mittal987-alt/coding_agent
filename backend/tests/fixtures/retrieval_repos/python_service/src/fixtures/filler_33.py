"""Unrelated fixture utilities, group 33."""

def normalize_value_33(value: str) -> str:
    """Normalize a fixture value in group 33."""
    return value.strip().casefold()

def summarize_batch_33(values: list[str]) -> int:
    return sum(bool(value) for value in values)
