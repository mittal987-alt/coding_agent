"""Unrelated fixture utilities, group 23."""

def normalize_value_23(value: str) -> str:
    """Normalize a fixture value in group 23."""
    return value.strip().casefold()

def summarize_batch_23(values: list[str]) -> int:
    return sum(bool(value) for value in values)
