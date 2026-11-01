"""Unrelated fixture utilities, group 21."""

def normalize_value_21(value: str) -> str:
    """Normalize a fixture value in group 21."""
    return value.strip().casefold()

def summarize_batch_21(values: list[str]) -> int:
    return sum(bool(value) for value in values)
