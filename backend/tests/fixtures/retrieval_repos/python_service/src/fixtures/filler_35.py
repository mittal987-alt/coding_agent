"""Unrelated fixture utilities, group 35."""

def normalize_value_35(value: str) -> str:
    """Normalize a fixture value in group 35."""
    return value.strip().casefold()

def summarize_batch_35(values: list[str]) -> int:
    return sum(bool(value) for value in values)
