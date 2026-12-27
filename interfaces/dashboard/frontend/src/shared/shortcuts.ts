// FR-X-013: platform-neutral shortcuts written as Mod+<key> render as
// ⌘<key> on macOS and Ctrl+<key> on Windows/Linux.
const MAC_PLATFORM_RE = /mac|iphone|ipad|ipod/i

export function detectPlatform(): string {
  if (typeof navigator === 'undefined') return ''
  const nav = navigator as Navigator & { userAgentData?: { platform?: string } }
  return nav.userAgentData?.platform || nav.platform || nav.userAgent || ''
}

export function isMacPlatform(platform?: string): boolean {
  const value = platform !== undefined ? platform : detectPlatform()
  return MAC_PLATFORM_RE.test(value)
}

export function formatShortcut(shortcut: string, platform?: string): string {
  const mac = isMacPlatform(platform)
  return shortcut.replace(/\bMod\+/g, mac ? '⌘' : 'Ctrl+')
}
