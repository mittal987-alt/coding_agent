"""Unrelated fixture utilities, group 19."""

def normalize_value_19(value: str) -> str:
    """Normalize a fixture value in group 19."""
    return value.strip().casefold()

def summarize_batch_19(values: list[str]) -> int:
    return sum(bool(value) for value in values)
