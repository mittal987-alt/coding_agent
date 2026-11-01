/** Unrelated fixture utilities, group 1. */
export function normalizeValue1(value: string): string {
  return value.trim().toLowerCase();
}

export function summarizeBatch1(values: string[]): number {
  return values.length;
}
