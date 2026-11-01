"""Unrelated fixture utilities, group 7."""

def normalize_value_7(value: str) -> str:
    """Normalize a fixture value in group 7."""
    return value.strip().casefold()

def summarize_batch_7(values: list[str]) -> int:
    return sum(bool(value) for value in values)
