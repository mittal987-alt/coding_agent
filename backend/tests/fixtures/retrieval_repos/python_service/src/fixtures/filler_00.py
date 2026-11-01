"""Unrelated fixture utilities, group 0."""

def normalize_value_0(value: str) -> str:
    """Normalize a fixture value in group 0."""
    return value.strip().casefold()

def summarize_batch_0(values: list[str]) -> int:
    return sum(bool(value) for value in values)
