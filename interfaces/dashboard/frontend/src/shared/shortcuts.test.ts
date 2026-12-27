import { describe, expect, it } from 'vitest'
import { formatShortcut, isMacPlatform } from './shortcuts'

describe('shortcuts', () => {
  it('detects macOS platforms vs Windows/Linux', () => {
    expect(isMacPlatform('MacIntel')).toBe(true)
    expect(isMacPlatform('macOS')).toBe(true)
    expect(isMacPlatform('Linux x86_64')).toBe(false)
    expect(isMacPlatform('Win32')).toBe(false)
  })

  it('formats Mod+ shortcuts per platform', () => {
    expect(formatShortcut('Mod+K', 'MacIntel')).toBe('⌘K')
    expect(formatShortcut('Mod+J', 'MacIntel')).toBe('⌘J')
    expect(formatShortcut('Mod+K', 'Linux x86_64')).toBe('Ctrl+K')
    expect(formatShortcut('Mod+Shift+P', 'Win32')).toBe('Ctrl+Shift+P')
  })
})
