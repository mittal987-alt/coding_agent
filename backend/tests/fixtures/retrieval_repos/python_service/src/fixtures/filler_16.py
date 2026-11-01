"""Unrelated fixture utilities, group 16."""

def normalize_value_16(value: str) -> str:
    """Normalize a fixture value in group 16."""
    return value.strip().casefold()

def summarize_batch_16(values: list[str]) -> int:
    return sum(bool(value) for value in values)
