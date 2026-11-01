"""Unrelated fixture utilities, group 9."""

def normalize_value_9(value: str) -> str:
    """Normalize a fixture value in group 9."""
    return value.strip().casefold()

def summarize_batch_9(values: list[str]) -> int:
    return sum(bool(value) for value in values)
