"""Unrelated fixture utilities, group 30."""

def normalize_value_30(value: str) -> str:
    """Normalize a fixture value in group 30."""
    return value.strip().casefold()

def summarize_batch_30(values: list[str]) -> int:
    return sum(bool(value) for value in values)
