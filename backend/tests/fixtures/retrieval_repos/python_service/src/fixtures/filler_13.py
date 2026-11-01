"""Unrelated fixture utilities, group 13."""

def normalize_value_13(value: str) -> str:
    """Normalize a fixture value in group 13."""
    return value.strip().casefold()

def summarize_batch_13(values: list[str]) -> int:
    return sum(bool(value) for value in values)
