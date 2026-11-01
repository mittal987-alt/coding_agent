"""Unrelated fixture utilities, group 27."""

def normalize_value_27(value: str) -> str:
    """Normalize a fixture value in group 27."""
    return value.strip().casefold()

def summarize_batch_27(values: list[str]) -> int:
    return sum(bool(value) for value in values)
