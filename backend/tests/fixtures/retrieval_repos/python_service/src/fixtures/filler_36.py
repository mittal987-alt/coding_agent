"""Unrelated fixture utilities, group 36."""

def normalize_value_36(value: str) -> str:
    """Normalize a fixture value in group 36."""
    return value.strip().casefold()

def summarize_batch_36(values: list[str]) -> int:
    return sum(bool(value) for value in values)
