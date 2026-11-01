"""Unrelated fixture utilities, group 37."""

def normalize_value_37(value: str) -> str:
    """Normalize a fixture value in group 37."""
    return value.strip().casefold()

def summarize_batch_37(values: list[str]) -> int:
    return sum(bool(value) for value in values)
