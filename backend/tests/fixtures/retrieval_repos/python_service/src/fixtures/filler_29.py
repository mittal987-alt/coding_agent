"""Unrelated fixture utilities, group 29."""

def normalize_value_29(value: str) -> str:
    """Normalize a fixture value in group 29."""
    return value.strip().casefold()

def summarize_batch_29(values: list[str]) -> int:
    return sum(bool(value) for value in values)
