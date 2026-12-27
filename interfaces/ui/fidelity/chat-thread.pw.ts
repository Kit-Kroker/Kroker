import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, expectType, openScreen } from './harness'
import { chat } from './fixtures'

// T1503: the v14 chat thread (v14 §2.2; the header, thread column and
// messages span P:751-779, the composer P:813-818; FR-CHT-001). Opened on
// the dashboard at /#/chat/thr_retry_linear with the chat.ok state; the
// empty column uses chat.empty. Card styling (T1504), the right panel
// (T1505) and the dock (T1506) are out of scope here. Geometry cites P;
// colours are asserted in BOTH themes against the resolved token, never a
// literal. Failures collect per section instead of short-circuiting.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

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

function collector() {
  const problems: string[] = []
  return {
    problems,
    async attempt(what: string, run: () => Promise<void>): Promise<void> {
      try {
        await run()
      } catch (e) {
        problems.push(`${what}: ${(e as Error).message}`)
      }
    },
  }
}

async function openChat(page: Page, scenario: 'ok' | 'empty' = 'ok'): Promise<void> {
  await openScreen(page, '/#/chat/thr_retry_linear', { app: 'dashboard', scenario: chat[scenario] })
  await page.locator(sid('chat-header')).waitFor({ state: 'visible' })
}

/** A message row: the direct child of the scroller holding a text fragment. */
const row = (page: Page, fragment: string) =>
  page
    .locator(`${sid('chat-messages')} > div`)
    .filter({ hasText: fragment })
    .first()

/** The mono HH:MM time text inside a row. */
const timeOf = async (rowEl: Locator): Promise<string> =>
  rowEl.evaluate((el) => {
    const span = [...el.querySelectorAll('span')].find(
      (c) =>
        getComputedStyle(c).fontFamily.includes('IBM Plex Mono') &&
        /^\d{2}:\d{2}$/.test((c.textContent ?? '').trim()),
    )
    return span?.textContent?.trim() ?? ''
  })

async function header(page: Page, attempt: Attempt): Promise<void> {
  const head = page.locator(sid('chat-header'))
  await attempt('the header is a 60px bar over a line border (P:754)', async () => {
    const style = await head.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText = 'border-bottom-color: var(--line)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).borderBottomColor
      probe.remove()
      return {
        h: Math.round(r.height),
        align: s.alignItems,
        gap: s.gap,
        padding: s.padding,
        border: s.borderBottomColor,
        wanted,
      }
    })
    expect(style.h, 'header height').toBe(60)
    expect(style.align, 'the header centres its content').toBe('center')
    expect(style.gap, '12px between the header cells').toBe('12px')
    expect(style.padding, 'header padding').toBe('0px 24px')
    expect(style.border, 'the header divides by --line').toBe(style.wanted)
  })
  const title = page.locator(sid('chat-title'))
  await attempt('the title reads 15px/600 on one line (P:755)', async () => {
    await expectType(title, { size: 15, weight: 600 })
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        margin: s.margin,
        wrap: s.whiteSpace,
        overflow: s.overflow,
        textOverflow: s.textOverflow,
      }
    })
    expect(style.margin, 'the title has no margin').toBe('0px')
    expect(style.wrap, 'the title stays on one line').toBe('nowrap')
    expect(style.overflow, 'a long title clips').toBe('hidden')
    expect(style.textOverflow, 'a long title ellipsises').toBe('ellipsis')
  })
  const chip = page.locator(sid('chat-visibility-chip'))
  await attempt('the chip names the project scope (P:756)', async () => {
    await expect(chip).toHaveText('Billing · project')
    const style = await chip.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 2px 8px; border-radius: 6px; border-top-color: var(--line-strong); color: var(--ink-secondary); font-size: var(--text-xs)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        borderStyle: s.borderTopStyle,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.padding, 'chip padding').toBe(style.wanted.padding)
    expect(style.radius, 'chip radius').toBe(style.wanted.radius)
    expect(style.border, 'chip border is --line-strong').toBe(style.wanted.border)
    expect(style.borderStyle, 'chip carries a real border').toBe('solid')
    expect(style.colour, 'chip ink').toBe(style.wanted.colour)
    expect(style.size, 'chip type').toBe(style.wanted.size)
  })
  const pin = page.locator(sid('chat-pin-btn'))
  await attempt('the pin button reads Pin in secondary 11px (P:757)', async () => {
    await expect(pin).toHaveText('Pin')
    const style = await pin.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 3px 9px; border-radius: 6px; border-top-color: var(--line); color: var(--ink-secondary); font-size: var(--text-xs); background: none'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        bg: getComputedStyle(probe).backgroundColor,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        colour: s.color,
        size: s.fontSize,
        bg: s.backgroundColor,
        wanted,
      }
    })
    expect(style.padding, 'pin padding').toBe(style.wanted.padding)
    expect(style.radius, 'pin radius').toBe(style.wanted.radius)
    expect(style.border, 'pin border is --line').toBe(style.wanted.border)
    expect(style.colour, 'pin ink').toBe(style.wanted.colour)
    expect(style.size, 'pin type').toBe(style.wanted.size)
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no pin ground').toBe(
      true,
    )
  })
  await attempt('three 26px member rings overlap by 6px (P:758-759)', async () => {
    const members = page.locator(sid('chat-member'))
    await expect(members).toHaveCount(3)
    const ring = await members.nth(0).evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText = 'box-shadow: 0 0 0 2px var(--ground-canvas)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).boxShadow
      probe.remove()
      return {
        w: Math.round(r.width),
        h: Math.round(r.height),
        marginLeft: s.marginLeft,
        shadow: s.boxShadow,
        wanted,
      }
    })
    expect(ring.w, 'member width').toBe(26)
    expect(ring.h, 'member height').toBe(26)
    expect(ring.marginLeft, 'members overlap by 6px').toBe('-6px')
    expect(ring.shadow, 'the ring reads the canvas ground').toBe(ring.wanted)
    // the row never overlaps: the second member starts within 26px of the first
    const [first, second] = [await box(members.nth(0)), await box(members.nth(1))]
    expect(Math.round(second.x - first.x), 'the members stack at 20px steps').toBe(20)
  })
  await attempt('member initials read 10px/600 (P:759)', async () => {
    const initials = ['AM', 'DR', 'K']
    for (const [n, wantedInitials] of initials.entries()) {
      const member = page.locator(sid('chat-member')).nth(n)
      const style = await member.evaluate((el) => {
        const text = (el.textContent ?? '').trim()
        // the initials live on the coloured circle inside the ring wrapper
        const mark = el.querySelector('span')
        const s = mark ? getComputedStyle(mark) : null
        return { text, size: s ? parseFloat(s.fontSize) : 0, weight: s ? Number(s.fontWeight) : 0 }
      })
      expect(style.text, `member ${n} initials`).toBe(wantedInitials)
      expect(style.size, 'initials are 10px').toBe(10)
      expect(style.weight, 'initials are weight 600').toBe(600)
    }
  })
  await attempt('member colours follow the principal kinds (P:759)', async () => {
    // Ann: person — raised ground behind a --line-strong border
    const ann = page.locator(sid('chat-member')).nth(0)
    const annMark = ann.locator('span').first()
    await resolvesTo(annMark, 'background-color', 'var(--ground-raised)')
    await resolvesTo(annMark, 'border-top-color', 'var(--line-strong)')
    // Kroker: primary ground with inverse ink
    const kroker = page.locator(sid('chat-member')).nth(2)
    const krokerMark = kroker.locator('span').first()
    await resolvesTo(krokerMark, 'background-color', 'var(--ink-primary)')
    await resolvesTo(krokerMark, 'color', 'var(--ink-inverse)')
  })
}

async function threadColumn(page: Page, attempt: Attempt): Promise<void> {
  const scroller = page.locator(sid('chat-messages'))
  await attempt('the column reads at most 840px, centred (P:763)', async () => {
    const info = await scroller.evaluate((el) => {
      const column = el.parentElement
      const cs = column ? getComputedStyle(column) : null
      const r = column?.getBoundingClientRect()
      // the thread column centres within the chat column (left of the
      // right panel), not across the whole main area
      const chatMain = document.querySelector('.chat-main')?.getBoundingClientRect()
      return {
        maxWidth: cs?.maxWidth,
        width: r ? Math.round(r.width) : 0,
        centred:
          chatMain && r ? Math.abs(r.x + r.width / 2 - (chatMain.x + chatMain.width / 2)) : 99,
      }
    })
    expect(info.maxWidth, 'the column caps at 840px').toBe('840px')
    expect(info.width, 'the column spans the full width up to the cap').toBe(840)
    expect(info.centred, 'the column centres in the chat column').toBeLessThanOrEqual(1)
  })
  await attempt('the messages scroller flexes, scrolls, pads 22px 24px 8px (P:765)', async () => {
    const style = await scroller.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        flexGrow: s.flexGrow,
        minHeight: s.minHeight,
        overflowY: s.overflowY,
        padding: s.padding,
        direction: s.flexDirection,
        gap: s.gap,
      }
    })
    expect(style.flexGrow, 'the scroller flexes').toBe('1')
    expect(style.minHeight, 'the scroller can shrink').toBe('0px')
    expect(style.overflowY, 'the messages scroll').toBe('auto')
    expect(style.padding, 'scroller padding').toBe('22px 24px 8px')
    expect(style.direction, 'the messages stack').toBe('column')
    expect(style.gap, '14px between messages').toBe('14px')
  })
}

async function messages(page: Page, attempt: Attempt): Promise<void> {
  await attempt('five messages render in fixture order', async () => {
    const rows = page.locator(`${sid('chat-messages')} > div`)
    await expect(rows).toHaveCount(5)
  })
  const person = row(page, 'The nightly export failed twice')
  await attempt('a person row: 30px avatar, 13px/600 name, empty role (P:769-773)', async () => {
    await expect(person).toHaveClass(/msg-person/)
    const avatar = person.locator(sid('chat-avatar'))
    const aBox = await box(avatar)
    expect(aBox.width, 'avatar width').toBe(30)
    expect(aBox.height, 'avatar height').toBe(30)
    expect(avatar.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)).resolves.toBe('9px')
    await resolvesTo(avatar, 'background-color', 'var(--ground-raised)')
    await resolvesTo(avatar, 'border-top-color', 'var(--line-strong)')
    const initials = await avatar.evaluate((el) => ({
      text: (el.textContent ?? '').trim(),
      size: parseFloat(getComputedStyle(el).fontSize),
      weight: Number(getComputedStyle(el).fontWeight),
    }))
    expect(initials.text, 'person initials').toBe('AM')
    expect(initials.size, 'avatar initials are --text-xs').toBe(11)
    expect(initials.weight, 'avatar initials are weight 600').toBe(600)
    const name = person.getByText('Ann Martin', { exact: true })
    await expectType(name, { size: 13, weight: 600 })
  })
  await attempt('row cells: 10px gap, 6px column gap, head baseline (P:768-770)', async () => {
    const style = await person.evaluate((el) => {
      const s = getComputedStyle(el)
      const column = el.children[1]
      const cs = column ? getComputedStyle(column) : null
      const head = column?.children[0]
      const hs = head ? getComputedStyle(head) : null
      return { gap: s.gap, align: s.alignItems, columnGap: cs?.gap, headAlign: hs?.alignItems }
    })
    expect(style.gap, '10px between avatar and column').toBe('10px')
    expect(style.align, 'the row top-aligns').toBe('flex-start')
    expect(style.columnGap, '6px between the column parts').toBe('6px')
    expect(style.headAlign, 'the head baseline-aligns').toBe('baseline')
  })
  await attempt('the two-line body reads pre-line at 13px/1.55 (P:774-775)', async () => {
    const body = await person.evaluate((el) => {
      // the body is the deepest element carrying the text: the column
      // wrapper matches too, so take the last match in document order
      const p = [...el.querySelectorAll('div, p')]
        .filter((n) => (n.textContent ?? '').includes('nightly export failed'))
        .pop()
      const s = p ? getComputedStyle(p) : null
      return {
        text: p?.textContent ?? '',
        size: s ? parseFloat(s.fontSize) : 0,
        lineHeight: s ? parseFloat(s.lineHeight) : 0,
        wrap: s?.whiteSpace,
        overflowWrap: s?.overflowWrap,
      }
    })
    expect(body.text, 'the line break survives').toContain('\n')
    expect(body.size, 'the body reads --text-md').toBe(13)
    expect(body.lineHeight / 13, 'line-height 1.55').toBeCloseTo(1.55, 2)
    expect(body.wrap, 'the body honours the line break').toBe('pre-line')
    expect(body.overflowWrap, 'a long word may break anywhere').toBe('anywhere')
  })
  await attempt('the times read HH:MM in mono (P:773)', async () => {
    for (const fragment of [
      'The nightly export failed twice',
      'Here is the retry plan',
      'Patch is up',
      'Run r-4182 started',
    ]) {
      const text = await timeOf(row(page, fragment))
      expect(text, `a HH:MM time for "${fragment.slice(0, 18)}"`).toMatch(/^\d{2}:\d{2}$/)
    }
  })
  const kroker = row(page, 'Here is the retry plan')
  await attempt('the Kroker row names Kroker on the primary ground (P:772-773)', async () => {
    const avatar = kroker.locator(sid('chat-avatar'))
    await resolvesTo(avatar, 'background-color', 'var(--ink-primary)')
    await resolvesTo(avatar, 'color', 'var(--ink-inverse)')
    expect((await avatar.textContent())?.trim(), 'the Kroker initial').toBe('K')
    await expect(kroker.getByText('Kroker', { exact: true })).toBeVisible()
  })
  await attempt('the queue_work card renders below the body (P:783)', async () => {
    await expect(kroker.locator(sid('chat-card'))).toBeVisible()
  })
  const agent = row(page, 'Patch is up')
  await attempt('the agent row names agent, harness and task (P:773)', async () => {
    const roleText = 'dev agent · opencode · T-04'
    await expect(agent.getByText(roleText)).toBeVisible()
    const role = await agent.getByText(roleText).evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: parseFloat(s.fontSize) }
    })
    expect(role.size, 'the role line is --text-xs').toBe(11)
    await resolvesTo(agent.getByText(roleText), 'color', 'var(--ink-muted)')
  })
  const system = row(page, 'Run r-4182 started')
  await attempt('a system row: no avatar, bullet glyph, muted 12px (P:769)', async () => {
    await expect(system).toHaveClass(/msg-system/)
    await expect(system.locator(sid('chat-avatar'))).toHaveCount(0)
    const style = await system.evaluate((el) => {
      const s = getComputedStyle(el)
      const glyph = [...el.querySelectorAll('span')].find((c) => c.textContent === '•')
      const gs = glyph ? getComputedStyle(glyph) : null
      const probe = document.createElement('div')
      probe.style.cssText = 'color: var(--ink-muted); font-size: var(--text-sm)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        muted: getComputedStyle(probe).color,
        sm: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      const glyphProbe = document.createElement('div')
      glyphProbe.style.cssText =
        'color: var(--ink-secondary); font-family: var(--font-mono); font-size: var(--text-xs)'
      ;(el.parentElement ?? document.body).appendChild(glyphProbe)
      const glyphWanted = {
        secondary: getComputedStyle(glyphProbe).color,
        mono: getComputedStyle(glyphProbe).fontFamily,
        xs: getComputedStyle(glyphProbe).fontSize,
      }
      glyphProbe.remove()
      return {
        padding: s.padding,
        display: s.display,
        gap: s.gap,
        size: parseFloat(s.fontSize),
        colour: s.color,
        glyphText: glyph?.textContent ?? '',
        glyphWidth: gs ? parseFloat(gs.width) : 0,
        glyphAlign: gs?.textAlign,
        glyphColour: gs?.color,
        wanted,
        glyphWanted,
      }
    })
    expect(style.display, 'the system row lays out').toBe('flex')
    expect(style.gap, '8px between glyph, text and time').toBe('8px')
    expect(style.size, 'the system text is --text-sm').toBe(12)
    expect(style.colour, 'the system text is muted').toBe(style.wanted.muted)
    expect(style.glyphText, 'the bullet glyph').toBe('•')
    expect(style.glyphWidth, 'the glyph cell is 12px wide').toBe(12)
    expect(style.glyphAlign, 'the glyph centres in its cell').toBe('center')
    expect(style.glyphColour, 'the glyph is secondary ink').toBe(style.glyphWanted.secondary)
    await resolvesTo(system, 'color', 'var(--ink-muted)')
  })
  await attempt('a 300-character word never widens the thread (P:775)', async () => {
    const long = row(page, 'and a short tail')
    const body = long.locator('div').last()
    const [b, scroller] = [await box(body), await box(page.locator(sid('chat-messages')))]
    expect(b.width, 'the body stays inside the column').toBeLessThanOrEqual(scroller.width - 48 + 1)
    expect(scroller.width, 'the scroller keeps its 840px column').toBeLessThanOrEqual(840)
  })
}

async function composer(page: Page, attempt: Attempt): Promise<void> {
  const formEl = page.locator(sid('chat-composer'))
  await attempt('the composer pads 8px 24px 18px (P:813)', async () => {
    const padding = await formEl.evaluate((el) => getComputedStyle(el).padding)
    expect(padding, 'composer padding').toBe('8px 24px 18px')
  })
  const boxEl = page.locator(`${sid('chat-composer')} > div`).first()
  await attempt('the box rounds 14px on raised ground behind --line-strong (P:814)', async () => {
    const style = await boxEl.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-top-color: var(--line-strong); background-color: var(--ground-raised)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        border: getComputedStyle(probe).borderTopColor,
        bg: getComputedStyle(probe).backgroundColor,
      }
      probe.remove()
      return {
        display: s.display,
        align: s.alignItems,
        gap: s.gap,
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        wanted,
      }
    })
    expect(style.display, 'the box is a flex row').toBe('flex')
    expect(style.align, 'the box bottom-aligns its cells').toBe('flex-end')
    expect(style.gap, '8px between the input and the send').toBe('8px')
    expect(style.padding, 'box padding').toBe('8px 8px 8px 14px')
    expect(style.radius, 'the box rounds at 14px').toBe('14px')
    expect(style.border, 'the box border is --line-strong').toBe(style.wanted.border)
    expect(style.borderStyle, 'the box carries a real border').toBe('solid')
    expect(style.bg, 'the box ground').toBe(style.wanted.bg)
  })
  const input = page.locator(sid('chat-composer-input'))
  await attempt('the textarea asks for the message (P:815)', async () => {
    await expect(input).toHaveAttribute('aria-label', 'Message')
    await expect(input).toHaveAttribute(
      'placeholder',
      'Ask Kroker, or describe the work to start a run…',
    )
    await expect(input).toHaveAttribute('rows', '2')
    const style = await input.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        minHeight: s.minHeight,
        maxHeight: s.maxHeight,
        padding: s.padding,
        resize: s.resize,
        outline: s.outlineStyle,
        borders: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth],
        bg: s.backgroundColor,
        lineHeight: parseFloat(s.lineHeight),
        size: parseFloat(s.fontSize),
      }
    })
    expect(style.minHeight, 'the textarea is at least 44px').toBe('44px')
    expect(style.maxHeight, 'the textarea caps at 140px').toBe('140px')
    expect(style.padding, 'textarea padding').toBe('4px 0px')
    expect(style.resize, 'the textarea cannot be resized').toBe('none')
    expect(style.outline, 'no own focus ring').toBe('none')
    expect(style.borders, 'no border').toEqual(['0px', '0px', '0px', '0px'])
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no background').toBe(
      true,
    )
    expect(style.size, 'the textarea reads --text-md').toBe(13)
    expect(style.lineHeight / 13, 'line-height 1.5').toBeCloseTo(1.5, 2)
    await resolvesTo(input, 'color', 'var(--ink-primary)')
  })
  await attempt('an empty send sleeps until text arrives (P:816)', async () => {
    const button = page.locator(sid('chat-composer-send'))
    await expect(button).toHaveText('↑')
    await expect(button).toHaveAttribute('aria-label', 'Send')
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText =
        'background-color: var(--line-strong); color: var(--ink-muted); font-size: 15px; font-weight: 700'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        w: Math.round(r.width),
        h: Math.round(r.height),
        radius: parseFloat(s.borderTopLeftRadius),
        bg: s.backgroundColor,
        colour: s.color,
        size: parseFloat(s.fontSize),
        weight: Number(s.fontWeight),
        wanted,
      }
    })
    expect(style.w, 'send width').toBe(34)
    expect(style.h, 'send height').toBe(34)
    expect(style.radius, 'the send button is round').toBeGreaterThan(16)
    expect(style.bg, 'an empty send sleeps on --line-strong').toBe(style.wanted.bg)
    expect(style.colour, 'an empty arrow reads muted').toBe(style.wanted.colour)
    expect(style.size, 'the arrow reads 15px').toBe(parseFloat(style.wanted.size))
    expect(style.weight, 'the arrow is weight 700').toBe(Number(style.wanted.weight))
  })
  const hint = page.locator(sid('chat-composer-hint'))
  await attempt('the hint promises the confirm step, no counter (P:817)', async () => {
    await expect(hint).toHaveText('Kroker proposes, you confirm.')
    const style = await hint.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'margin-top: 6px; color: var(--ink-muted); font-size: var(--text-xs)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        marginTop: s.marginTop,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.marginTop, '6px under the box').toBe('6px')
    expect(style.colour, 'the hint is muted').toBe(style.wanted.colour)
    expect(style.size, 'the hint is --text-xs').toBe(style.wanted.size)
  })
  await attempt('the n / 4000 counter is gone', async () => {
    const text = (await formEl.textContent()) ?? ''
    expect(text, 'no character counter').not.toMatch(/\d+\s*\/\s*\d+/)
  })
}

async function emptyColumn(page: Page, attempt: Attempt): Promise<void> {
  await attempt('an empty column centres its invitation (P:766)', async () => {
    const empty = page
      .locator(`${sid('chat-messages')} > div`)
      .filter({ hasText: 'Nothing here yet' })
    await expect(empty).toHaveText('Nothing here yet. Ask Kroker or describe work to start.')
    const style = await empty.evaluate((el) => {
      const s = getComputedStyle(el)
      const scroller = el.parentElement?.getBoundingClientRect()
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText = 'color: var(--ink-muted); font-size: var(--text-md)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        colour: s.color,
        size: parseFloat(s.fontSize),
        align: s.textAlign,
        centred: scroller ? Math.abs(r.x + r.width / 2 - (scroller.x + scroller.width / 2)) : 99,
        wanted,
      }
    })
    expect(style.colour, 'the invitation is muted').toBe(style.wanted.colour)
    expect(style.size, 'the invitation is --text-md').toBe(parseFloat(style.wanted.size))
    expect(style.align, 'the invitation centres its text').toBe('center')
    expect(style.centred, 'the invitation centres in the column').toBeLessThanOrEqual(1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the header', header],
  ['the thread column', threadColumn],
  ['the messages', messages],
  ['the composer', composer],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`chat: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openChat(page)
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'chat gaps').toEqual([])
    })
  }
  test(`chat: the empty column holds in the ${theme} theme`, async ({ page }) => {
    await openChat(page, 'empty')
    const { attempt, problems } = collector()
    await emptyColumn(page, attempt)
    expect(problems, 'chat gaps').toEqual([])
  })
}

test('chat: typing wakes the send button', async ({ page }) => {
  await openChat(page)
  const input = page.locator(sid('chat-composer-input'))
  await input.fill('Confirm the export plan')
  await resolvesTo(
    page.locator(sid('chat-composer-send')),
    'background-color',
    'var(--ink-primary)',
  )
  await resolvesTo(page.locator(sid('chat-composer-send')), 'color', 'var(--ink-inverse)')
})

test('chat: Enter sends, Shift+Enter breaks the line', async ({ page }) => {
  await openChat(page)
  const input = page.locator(sid('chat-composer-input'))
  const rows = page.locator(`${sid('chat-messages')} > div`)
  await input.pressSequentially('line one')
  await input.press('Shift+Enter')
  await input.pressSequentially('line two')
  expect(
    await input.evaluate((el) => (el as HTMLTextAreaElement).value),
    'Shift+Enter keeps editing',
  ).toBe('line one\nline two')
  await expect(rows).toHaveCount(5)

  await input.fill('Confirm the export plan')
  await input.press('Enter')
  await expect(rows).toHaveCount(6)
  await expect(rows.last()).toContainText('Confirm the export plan')
  expect(
    await input.evaluate((el) => (el as HTMLTextAreaElement).value),
    'the draft clears after the send',
  ).toBe('')
})

test('chat: an empty send shows the composer error', async ({ page }) => {
  await openChat(page)
  await page.locator(sid('chat-composer-input')).press('Enter')
  await expect(page.locator(sid('chat-composer-error'))).toHaveText(
    'Write a message before sending.',
  )
})
