import { afterEach, describe, expect, it } from 'vitest'
import { decodeClassB, resetClassBDecoder, setClassBDecoder } from './classB'

describe('decodeClassB', () => {
  afterEach(() => {
    resetClassBDecoder()
  })

  it('returns the input unchanged by default (self-hosted)', () => {
    expect(decodeClassB('Ship billing exports')).toBe('Ship billing exports')
  })

  it('delegates to a registered decoder and resets cleanly', () => {
    setClassBDecoder((value) => `decoded:${value}`)
    expect(decodeClassB('cipher')).toBe('decoded:cipher')

    resetClassBDecoder()
    expect(decodeClassB('plain')).toBe('plain')
  })
})
