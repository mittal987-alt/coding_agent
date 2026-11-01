/** Unrelated fixture utilities, group 2. */
export function normalizeValue2(value: string): string {
  return value.trim().toLowerCase();
}

export function summarizeBatch2(values: string[]): number {
  return values.length;
}
