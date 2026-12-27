// FR-X-017: every class-B text field passes through one decode entry point
// (identity in self-hosted; decodes via customer key in hybrid).
export type ClassBDecoder = (value: string) => string

const identityDecoder: ClassBDecoder = (value) => value
let activeDecoder: ClassBDecoder = identityDecoder

export function setClassBDecoder(decoder: ClassBDecoder): void {
  activeDecoder = decoder
}

export function resetClassBDecoder(): void {
  activeDecoder = identityDecoder
}

export function decodeClassB(value: string): string {
  return activeDecoder(value)
}
