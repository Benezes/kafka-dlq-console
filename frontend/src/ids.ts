let sequence = 0;

export function nextId(): string {
  sequence += 1;
  return `row-${sequence}`;
}
