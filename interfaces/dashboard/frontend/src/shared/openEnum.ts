// FR-X-016: open-enum values render known labels when mapped and degrade
// safely to the raw value when an unknown future enum arrives.
export interface ResolvedOpenEnum {
  label: string
  known: boolean
}

export function resolveOpenEnum(
  value: string,
  labels: Readonly<Record<string, string>>,
): ResolvedOpenEnum {
  if (Object.prototype.hasOwnProperty.call(labels, value)) {
    return { label: labels[value] ?? value, known: true }
  }
  return { label: value, known: false }
}
