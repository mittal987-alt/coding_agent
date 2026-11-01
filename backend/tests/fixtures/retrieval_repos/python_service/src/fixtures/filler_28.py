"""Unrelated fixture utilities, group 28."""

def normalize_value_28(value: str) -> str:
    """Normalize a fixture value in group 28."""
    return value.strip().casefold()

def summarize_batch_28(values: list[str]) -> int:
    return sum(bool(value) for value in values)
