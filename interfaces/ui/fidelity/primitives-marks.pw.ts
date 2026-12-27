import { expect, test, type Locator, type Page } from '@playwright/test'
import { expectBox, expectType, openScreen } from './harness'

// T1301: identity and zone marks (v14 §0, §1.1). The numbers come from the
// frozen spec citations below — never from the prototype file. Colours are
// asserted in BOTH themes (dark first, then light) by comparing computed
// styles against the resolved token, never a hex literal; geometry and type
// are theme-invariant but run in both sweeps anyway. One test per component
// so a missing rule in one mark cannot mask the others.

const at = (component: string, profile: string) => `#showcase-${component}-${profile}`

/** The element's computed `property` must equal a probe styled with
 * `declaration` (a var() expression) in the current theme. */
async function resolvesTo(target: Locator, property: string, declaration: string): Promise<void> {
  const { got, wanted } = await target.evaluate(
    (node, { property, declaration }) => {
      const probe = document.createElement('div')
      probe.style.setProperty(property, declaration)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      const got = getComputedStyle(node).getPropertyValue(property)
      return { got, wanted }
    },
    { property, declaration },
  )
  expect(got, `${target}: ${property} must resolve ${declaration}`).toBe(wanted)
}

async function statusPips(page: Page): Promise<void> {
  // clause: STATUS_PIP-1
  // S §1.1; P:76: the 8x8 dot size lives here (fidelity-only pixel reach).
  const pip = (kind: string) => page.locator(`${at('status_pip', kind)} .cmp-status-pip`)
  for (const [kind, token] of [
    ['running', '--status-running'],
    ['blocked', '--status-waiting'],
    ['waiting', '--status-waiting'],
    ['failed', '--status-failed'],
    ['done', '--status-done'],
    ['completed', '--status-done'],
  ] as const) {
    // S §1.1: filled kinds ride the status tokens.
    await resolvesTo(pip(kind), 'background-color', `var(${token})`)
  }
  for (const kind of ['running', 'blocked', 'waiting', 'failed', 'done', 'completed']) {
    // S §1.1; P:76: every pip is an 8x8 dot.
    await expectBox(pip(kind), { width: 8, height: 8 })
  }
  // P:76: queued is hollow — a 1.5px inset ring in --status-running.
  await resolvesTo(pip('queued'), 'box-shadow', 'inset 0 0 0 1.5px var(--status-running)')
}

async function avatars(page: Page): Promise<void> {
  // clause: PRINCIPAL_AVATAR-5
  // P:5040-5042: the 20x20 / 22x22 mark sizes live here.
  const avatar = (profile: string) => page.locator(`${at('principal_avatar', profile)}`)
  // P:5040-5042: sm 20x20, mark type 9.5px/600.
  await expectBox(avatar('compact').locator('.mark'), { width: 20, height: 20 })
  await expectType(avatar('compact').locator('.mark'), { size: 9.5, weight: 600 })
  // P:1413-1415: md 22x22, mark type 10px/600.
  await expectBox(avatar('person').locator('.mark'), { width: 22, height: 22 })
  await expectType(avatar('person').locator('.mark'), { size: 10, weight: 600 })
  const personRadius = await avatar('person')
    .locator('.mark')
    .evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
  expect(personRadius, 'person mark is round').not.toBe('0px')
  // P:1413-1415: kroker is a filled square at radius-3.
  const krokerMark = avatar('kroker').locator('.mark')
  await expectType(krokerMark, { size: 10, weight: 600 })
  await resolvesTo(krokerMark, 'background-color', 'var(--ink-primary)')
  const krokerRadius = await krokerMark.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
  expect(krokerRadius, 'kroker mark radius').toBe('3px')
  // P:5040-5042: agent mark — dashed line-strong on ground-raised, BU.
  const agentMark = avatar('agent-project').locator('.mark')
  await expectBox(agentMark, { width: 22, height: 22 })
  await expectType(agentMark, { size: 10, weight: 600 })
  await expect(agentMark).toHaveText('BU')
  const agentBorder = await agentMark.evaluate((el) => {
    const s = getComputedStyle(el)
    return { style: s.borderTopStyle, width: s.borderTopWidth }
  })
  expect(agentBorder.style, 'agent mark border is dashed').toBe('dashed')
  expect(agentBorder.width, 'agent mark border width').toBe('1px')
  await resolvesTo(agentMark, 'border-top-color', 'var(--line-strong)')
  await resolvesTo(agentMark, 'background-color', 'var(--ground-raised)')
  await resolvesTo(agentMark, 'color', 'var(--ink-secondary)')
  const agentRadius = await agentMark.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
  expect(agentRadius, 'agent mark radius').toBe('4px')
  // P:5040-5042: agent name reads mono at --text-md/500.
  const agentName = avatar('agent-project').locator('.name')
  await expect(agentName).toHaveText('ses_bld_02')
  await expectType(agentName, { size: 13, weight: 500, family: 'mono' })
  // P:5040-5042: the agent chip — 10.5px, radius-md, running border and text.
  const chip = avatar('agent-project').locator('.chip')
  await expectType(chip, { size: 10.5 })
  const chipRadius = await chip.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
  expect(chipRadius, 'agent chip radius').toBe('8px')
  await resolvesTo(chip, 'border-top-color', 'var(--status-running)')
  await resolvesTo(chip, 'color', 'var(--status-running)')
}

async function modeChips(page: Page): Promise<void> {
  // clause: MODE_CHIP-4
  // P:718, 4435: the 10.5px sans size and radius-5 live here.
  const modeChip = (mode: string) => page.locator(`${at('mode_chip', mode)} .cmp-mode-chip`)
  const modeCases: Array<[string, string, string]> = [
    ['chain', '--line', '--ink-muted'],
    ['unknown', '--line', '--ink-muted'],
    ['swarm', '--status-running', '--status-running'],
  ]
  for (const [mode, borderToken, textToken] of modeCases) {
    // P:718, 4435: 10.5px sans, radius-5, transparent background.
    await expectType(modeChip(mode), { size: 10.5 })
    const radius = await modeChip(mode).evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
    expect(radius, `${mode} chip radius`).toBe('5px')
    await resolvesTo(modeChip(mode), 'background-color', 'transparent')
    await resolvesTo(modeChip(mode), 'border-top-color', `var(${borderToken})`)
    await resolvesTo(modeChip(mode), 'color', `var(${textToken})`)
  }
}

async function trustZones(page: Page): Promise<void> {
  // clause: TRUST_ZONE_FRAME-1
  // clause: TRUST_ZONE_FRAME-2
  // clause: TRUST_ZONE_FRAME-4
  // P:5044 / P:1550: the 1px border widths, radius-10 and the 10.5px sans
  // label size live here.
  const zone = (name: string) => page.locator(`${at('trust_zone_frame', name)} .cmp-trust-zone`)
  const zones: Array<[string, 'dashed' | 'solid', string, string]> = [
    ['agent', 'dashed', '--line-strong', '--status-running'],
    ['system', 'solid', '--line', '--status-done'],
  ]
  for (const [name, style, borderToken, labelToken] of zones) {
    // S §0; P:5044 / P:1550: dashed agent vs solid system, radius-10,
    // transparent ground, labels in the zone colour.
    const border = await zone(name).evaluate((el) => {
      const s = getComputedStyle(el)
      return { style: s.borderTopStyle, width: s.borderTopWidth }
    })
    expect(border.style, `${name} zone border style`).toBe(style)
    expect(border.width, `${name} zone border width`).toBe('1px')
    await resolvesTo(zone(name), 'border-top-color', `var(${borderToken})`)
    await resolvesTo(zone(name), 'background-color', 'transparent')
    const radius = await zone(name).evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
    expect(radius, `${name} zone radius`).toBe('10px')
    await expectType(zone(name).locator('.label'), { size: 10.5 })
    await resolvesTo(zone(name).locator('.label'), 'color', `var(${labelToken})`)
  }
}

async function quotaBars(page: Page): Promise<void> {
  // clause: QUOTA_BAR-1
  // clause: QUOTA_BAR-5
  // P:1053 / P:1146: the 4px track height, radius-2 and the 12px usage size
  // live here.
  const bar = (profile: string) => page.locator(`${at('quota_bar', profile)} .cmp-quota-bar`)
  // P:1053: the track is a 4px rail at radius-2 on ground-raised.
  const track = bar('normal').locator('.track')
  await expectBox(track, { height: 4 })
  await resolvesTo(track, 'border-top-left-radius', 'var(--radius-2)')
  await resolvesTo(track, 'background-color', 'var(--ground-raised)')
  // P:1651: fills ride the usage state.
  await resolvesTo(bar('normal').locator('.fill'), 'background-color', 'var(--ink-secondary)')
  await resolvesTo(bar('warning-80').locator('.fill'), 'background-color', 'var(--status-waiting)')
  await resolvesTo(bar('exceeded').locator('.fill'), 'background-color', 'var(--status-failed)')
  // P:1146: usage numbers read mono at --text-sm.
  await expectType(bar('normal').locator('.usage'), { size: 12, family: 'mono' })
}

async function diffViews(page: Page): Promise<void> {
  // clause: DIFF_VIEW-2
  // clause: DIFF_VIEW-5
  // P:1691-1694: the 12.5px size, 3px 9px padding and radius-7 live here.
  const root = page.locator(`${at('diff_view', 'mixed')} .cmp-diff-view`)
  // P:1691-1694: container rounds at radius-7.
  const viewRadius = await root.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
  expect(viewRadius, 'diff container radius').toBe('7px')
  // P:1691-1694: lines are mono 12.5px, line-height 1.55, padding 3px 9px,
  // text in --ink-primary.
  const line = root.locator('.cmp-diff-line').first()
  await expectType(line, { size: 12.5, family: 'mono' })
  const lineMetrics = await line.evaluate((el) => {
    const s = getComputedStyle(el)
    return {
      size: parseFloat(s.fontSize),
      lineHeight: parseFloat(s.lineHeight),
      top: parseFloat(s.paddingTop),
      left: parseFloat(s.paddingLeft),
    }
  })
  expect(lineMetrics.lineHeight / lineMetrics.size, 'diff line height ratio').toBeCloseTo(1.55, 2)
  expect(lineMetrics.top, 'diff line padding top').toBe(3)
  expect(lineMetrics.left, 'diff line padding left').toBe(9)
  await resolvesTo(line, 'color', 'var(--ink-primary)')
  await resolvesTo(
    root.locator('.cmp-diff-line-add'),
    'background-color',
    'var(--status-done-tint)',
  )
  await resolvesTo(
    root.locator('.cmp-diff-line-remove'),
    'background-color',
    'var(--status-failed-tint)',
  )
  await resolvesTo(root.locator('.cmp-diff-line-add'), 'color', 'var(--ink-primary)')
}

const SWEEPS: Array<[string, (page: Page) => Promise<void>]> = [
  ['status pips', statusPips],
  ['principal avatars', avatars],
  ['mode chips', modeChips],
  ['trust zone frames', trustZones],
  ['quota bars', quotaBars],
  ['diff views', diffViews],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of SWEEPS) {
    test(`identity marks: ${name} hold in the ${theme} theme`, async ({ page }) => {
      await openScreen(page, '/', { app: 'showcase', theme })
      await sweep(page)
    })
  }
}
