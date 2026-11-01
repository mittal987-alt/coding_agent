"""Unrelated fixture utilities, group 14."""

def normalize_value_14(value: str) -> str:
    """Normalize a fixture value in group 14."""
    return value.strip().casefold()

def summarize_batch_14(values: list[str]) -> int:
    return sum(bool(value) for value in values)
