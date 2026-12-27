import { expect, test, type Locator, type Page } from '@playwright/test'
import { expectBox, openScreen } from './harness'
import { sidebar } from './fixtures'

// T1402: the v14 sidebar (v14 §1.1; the sidebar spans P:32-97, cited per
// section below; width 260px per D1). The numbers come from the frozen
// citations — never from the prototype file. Colours are asserted in BOTH
// themes against the resolved token; geometry is asserted here only.
// Failures collect per section instead of short-circuiting.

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

async function shellChrome(page: Page, attempt: Attempt): Promise<void> {
  // D1; P:32-35 — the shell: 260px wide, padding 12px 10px 10px, shell
  // ground, only a right border in --line.
  const aside = page.locator('.cmp-console-sidebar')
  const chrome = await aside.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText =
      'width: 260px; background-color: var(--ground-shell); border-right-color: var(--line)'
    el.appendChild(probe)
    const wanted = {
      width: getComputedStyle(probe).width,
      bg: getComputedStyle(probe).backgroundColor,
      border: getComputedStyle(probe).borderRightColor,
    }
    probe.remove()
    return {
      width: parseFloat(s.width),
      paddingTop: s.paddingTop,
      paddingLeft: s.paddingLeft,
      paddingBottom: s.paddingBottom,
      bg: s.backgroundColor,
      borderRightWidth: s.borderRightWidth,
      borderRightColour: s.borderRightColor,
      wanted,
    }
  })
  await attempt('aside width 260px (D1)', async () => {
    expect(chrome.width, 'sidebar width').toBe(260)
  })
  await attempt('aside padding 12px 10px 10px', async () => {
    expect(chrome.paddingTop, 'aside padding top').toBe('12px')
    expect(chrome.paddingLeft, 'aside padding left').toBe('10px')
    expect(chrome.paddingBottom, 'aside padding bottom').toBe('10px')
  })
  await attempt('new chat is active on the home route', async () => {
    expect(
      await page.locator(sid('new-chat')).evaluate((el) => el.classList.contains('is-active')),
    ).toBe(true)
  })
  await attempt('aside ground and right border', async () => {
    expect(chrome.bg, 'aside ground').toBe(chrome.wanted.bg)
    expect(chrome.borderRightWidth, 'aside right border width').toBe('1px')
    expect(chrome.borderRightColour, 'aside right border colour').toBe(chrome.wanted.border)
  })
  await attempt('new chat is active on the home route', async () => {
    const active = await page
      .locator(sid('new-chat'))
      .evaluate((el) => el.classList.contains('is-active'))
    expect(active, 'New chat is active on / and /home').toBe(true)
  })
}

async function switcherFace(page: Page, attempt: Attempt): Promise<void> {
  // P:36-42 — the switcher button and its two-line face.
  const face = page.locator(sid('project-switcher'))
  const metrics = await face.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText = 'border-top-color: var(--line); background-color: var(--ground-canvas)'
    el.appendChild(probe)
    const borderWanted = getComputedStyle(probe).borderTopColor
    const bgWanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return {
      top: s.paddingTop,
      left: s.paddingLeft,
      radius: s.borderTopLeftRadius,
      border: s.borderTopColor,
      bg: s.backgroundColor,
      gap: s.gap,
      borderWanted,
      bgWanted,
    }
  })
  await attempt('switcher metrics', async () => {
    expect(metrics.top, 'switcher padding top').toBe('7px')
    expect(metrics.left, 'switcher padding left').toBe('8px')
    expect(metrics.radius, 'switcher radius').toBe('9px')
    expect(metrics.border, 'switcher border').toBe(metrics.borderWanted)
    expect(metrics.bg, 'switcher background').toBe(metrics.bgWanted)
    expect(metrics.gap, 'switcher gap').toBe('10px')
  })
  await attempt('switcher mark', async () => {
    const mark = face.locator('.switcher-mark')
    await expectBox(mark, { width: 26, height: 26 })
    const style = await mark.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-radius: var(--radius-7); background-color: var(--ink-primary); color: var(--ground-shell); font-size: 13px; font-weight: 600'
      el.appendChild(probe)
      const wanted = {
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        text: el.textContent,
        got: {
          radius: s.borderTopLeftRadius,
          bg: s.backgroundColor,
          colour: s.color,
          size: s.fontSize,
          weight: s.fontWeight,
        },
        wanted,
      }
    })
    expect(style.text, 'the mark reads K').toBe('K')
    expect(style.got.radius, 'mark radius').toBe(style.wanted.radius)
    expect(style.got.bg, 'mark ground').toBe(style.wanted.bg)
    expect(style.got.colour, 'mark text colour').toBe(style.wanted.colour)
    expect(style.got.size, 'mark font size').toBe(style.wanted.size)
    expect(style.got.weight, 'mark font weight').toBe(style.wanted.weight)
  })
  await attempt('switcher lines', async () => {
    const lines = await face.evaluate((el) => {
      const label = el.querySelector('.switcher-label')
      const name = el.querySelector('.switcher-project-name')
      const dot = el.querySelector('.switcher-project-dot')
      const probe = document.createElement('div')
      probe.style.cssText =
        'font-size: 11px; color: var(--ink-muted); border-radius: var(--radius-2)'
      el.appendChild(probe)
      const mutedSize = getComputedStyle(probe).fontSize
      const mutedColour = getComputedStyle(probe).color
      probe.remove()
      return {
        label: label?.textContent ?? '',
        name: name?.textContent ?? '',
        labelSize: label ? getComputedStyle(label).fontSize : '',
        labelColour: label ? getComputedStyle(label).color : '',
        nameSize: name ? getComputedStyle(name).fontSize : '',
        nameWeight: name ? Number(getComputedStyle(name).fontWeight) : 0,
        dotWidth: dot ? parseFloat(getComputedStyle(dot).width) : 0,
        dotHeight: dot ? parseFloat(getComputedStyle(dot).height) : 0,
        dotRadius: dot ? getComputedStyle(dot).borderTopLeftRadius : '',
        mutedSize,
        mutedColour,
      }
    })
    // the console opens on All projects: the second line reads All projects
    expect(lines.label, 'the first line names workspace and company').toBe('Kroker · Acme')
    expect(lines.labelSize, 'workspace line size').toBe('11px')
    expect(lines.labelColour, 'workspace line colour').toBe(lines.mutedColour)
    expect(lines.name, 'the second line names the project').toBe('All projects')
    expect(lines.nameSize, 'project name size').toBe('13px')
    expect(lines.nameWeight, 'project name weight').toBe(600)
    expect(lines.dotWidth, 'project dot width').toBe(8)
    expect(lines.dotHeight, 'project dot height').toBe(8)
    expect(lines.dotRadius, 'project dot radius').toBe('2px')
  })
  await attempt('selecting a project moves the project line', async () => {
    await page.locator(sid('project-switcher')).click()
    await page
      .locator(`${sid('project-menu')} [data-testid="project-option"]`)
      .first()
      .click()
    const name = await page
      .locator(`${sid('project-switcher')} .switcher-project-name`)
      .textContent()
    expect(name, 'the project line follows the selection').toBe('Billing')
  })
}

async function projectMenu(page: Page, attempt: Attempt): Promise<void> {
  // P:44-50 — the open project menu.
  await page.locator(sid('project-switcher')).click()
  const menu = page.locator(sid('project-menu'))
  const menuStyle = await menu.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText =
      'background-color: var(--ground-raised); border-top-color: var(--line-strong); box-shadow: var(--shadow-overlay)'
    el.appendChild(probe)
    const wanted = {
      bg: getComputedStyle(probe).backgroundColor,
      border: getComputedStyle(probe).borderTopColor,
      shadow: getComputedStyle(probe).boxShadow,
    }
    probe.remove()
    return {
      radius: s.borderTopLeftRadius,
      bg: s.backgroundColor,
      border: s.borderTopColor,
      shadow: s.boxShadow,
      padding: s.padding,
      wanted,
    }
  })
  await attempt('menu chrome', async () => {
    expect(menuStyle.radius, 'menu radius').toBe('10px')
    expect(menuStyle.bg, 'menu ground').toBe(menuStyle.wanted.bg)
    expect(menuStyle.border, 'menu border').toBe(menuStyle.wanted.border)
    expect(menuStyle.shadow, 'menu shadow').toBe(menuStyle.wanted.shadow)
    expect(menuStyle.padding, 'menu padding').toBe('6px')
  })
  await attempt('menu heading', async () => {
    const heading = await menu.locator('.menu-heading').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 11px; color: var(--ink-muted)'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const colourWanted = getComputedStyle(probe).color
      probe.remove()
      return { text: el.textContent, size: s.fontSize, colour: s.color, sizeWanted, colourWanted }
    })
    expect(heading.text, 'menu heading').toBe('Projects')
    expect(heading.size, 'heading size').toBe(heading.sizeWanted)
    expect(heading.colour, 'heading colour').toBe(heading.colourWanted)
  })
  await attempt('option metrics', async () => {
    const option = await menu
      .locator('[data-testid="project-option"]')
      .first()
      .evaluate((el) => {
        const s = getComputedStyle(el)
        const dot = el.querySelector('.project-dot')
        const name = el.querySelector('.project-name')
        const desc = el.querySelector('.project-desc')
        return {
          top: s.paddingTop,
          left: s.paddingLeft,
          radius: s.borderTopLeftRadius,
          dotWidth: dot ? parseFloat(getComputedStyle(dot).width) : 0,
          dotRadius: dot ? getComputedStyle(dot).borderTopLeftRadius : '',
          nameSize: name ? getComputedStyle(name).fontSize : '',
          descSize: desc ? getComputedStyle(desc).fontSize : '',
        }
      })
    expect(option.top, 'option padding top').toBe('7px')
    expect(option.left, 'option padding left').toBe('8px')
    expect(option.radius, 'option radius').toBe('7px')
    expect(option.dotWidth, 'option dot width').toBe(8)
    expect(option.dotRadius, 'option dot radius').toBe('2px')
    expect(option.nameSize, 'option name size').toBe('13px')
    expect(option.descSize, 'option desc size').toBe('11px')
  })
  await attempt('option description colour', async () => {
    await resolvesTo(
      menu.locator('[data-testid="project-option"] .project-desc').first(),
      'color',
      'var(--ink-muted)',
    )
  })
  await attempt('All projects describes its scope', async () => {
    const desc = await menu
      .locator('[data-testid="project-option-all"] .project-desc')
      .textContent()
    expect(desc, 'All projects description').toBe('Everything you can see')
  })
  await attempt('menu has a divider and the two actions', async () => {
    const separators = await menu.locator('.menu-sep').count()
    expect(separators, 'a divider between the options and the actions').toBeGreaterThan(0)
    await expect(menu.locator('[data-testid="project-settings-action"]')).toHaveText(
      'Project settings',
    )
    await expect(menu.locator('[data-testid="new-project-action"]')).toHaveText('+ New project')
    const size = await menu
      .locator('[data-testid="project-settings-action"] .project-name')
      .evaluate((el) => ({
        size: getComputedStyle(el).fontSize,
        colour: getComputedStyle(el).color,
        probe: (() => {
          const probe = document.createElement('div')
          probe.style.color = 'var(--ink-secondary)'
          el.appendChild(probe)
          const wanted = getComputedStyle(probe).color
          probe.remove()
          return wanted
        })(),
      }))
    expect(size.size, 'settings action size').toBe('13px')
    expect(size.colour, 'settings action colour').toBe(size.probe)
  })
  await attempt('the check marks the current project', async () => {
    const checked = menu.locator('[role="menuitemradio"][aria-checked="true"]')
    await expect(checked).toHaveCount(1)
    await expect(checked.locator('.check')).toHaveText('✓')
  })
  await page.keyboard.press('Escape')
}

async function navRows(page: Page, attempt: Attempt): Promise<void> {
  // P:44-58 — New chat first, then the glyph rows with badges. The inbox row
  // is the active one on /inbox.
  const row = (id: string) => page.locator(sid('sidebar-nav-' + id))
  const newChat = page.locator(sid('new-chat'))
  // hash routing: the dashboard routes live after '#'
  await openScreen(page, '/#/inbox', { app: 'dashboard', scenario: sidebar })
  await attempt('new chat is first with its glyph', async () => {
    const newBox = await newChat.boundingBox()
    const inboxBox = await row('inbox').boundingBox()
    expect(newBox && inboxBox, 'both render').toBeTruthy()
    expect(newBox!.y, 'new chat sits above the nav rows').toBeLessThan(inboxBox!.y)
    expect(await newChat.locator('.nav-glyph').textContent()).toBe('+')
  })
  await attempt('new chat is inert off the home routes', async () => {
    expect(await newChat.evaluate((el) => el.classList.contains('is-active'))).toBe(false)
  })
  await attempt('glyph boxes are present, hidden, 16px and secondary', async () => {
    for (const id of [
      'inbox',
      'work',
      'artifacts',
      'brain',
      'factory',
      'lab',
      'automations',
      'metrics',
    ]) {
      const glyph = row(id).locator('.nav-glyph')
      await expect(glyph).toBeVisible()
      await expect(glyph).toHaveAttribute('aria-hidden', 'true')
    }
    const glyph = row('inbox').locator('.nav-glyph')
    const got = await glyph.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.width = '16px'
      probe.style.color = 'var(--ink-secondary)'
      el.appendChild(probe)
      const wanted = {
        width: parseFloat(getComputedStyle(probe).width),
        colour: getComputedStyle(probe).color,
      }
      probe.remove()
      return { width: parseFloat(s.width), colour: s.color, wanted }
    })
    expect(got.width, 'glyph box width').toBe(got.wanted.width)
    expect(got.colour, 'glyph colour').toBe(got.wanted.colour)
  })
  await attempt('row metrics', async () => {
    const s = await row('work').evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.borderRadius = 'var(--radius-md)'
      el.appendChild(probe)
      const radius = getComputedStyle(probe).borderTopLeftRadius
      probe.remove()
      return {
        top: cs.paddingTop,
        left: cs.paddingLeft,
        radius,
        size: cs.fontSize,
        gap: cs.gap,
      }
    })
    expect(s.top, 'row padding top').toBe('7px')
    expect(s.left, 'row padding left').toBe('10px')
    expect(s.radius, 'row radius').toBe('8px')
    expect(s.radius, 'row radius is radius-md (8px)').toBe('8px')
    expect(s.size, 'row font size').toBe('14px')
    expect(s.gap, 'row glyph gap').toBe('10px')
  })
  await attempt('nav rows separate by 1px', async () => {
    const gap = await page.locator('.nav-list').evaluate((el) => getComputedStyle(el).gap)
    expect(gap, 'nav rows separate by 1px').toBe('1px')
  })
  await attempt('active inbox row', async () => {
    const s = await row('inbox').evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'background-color: var(--ground-raised); color: var(--ink-primary); font-weight: 500'
      el.appendChild(probe)
      const wanted = {
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return { bg: cs.backgroundColor, colour: cs.color, weight: cs.fontWeight, wanted }
    })
    expect(s.bg, 'active row ground').toBe(s.wanted.bg)
    expect(s.colour, 'active row ink').toBe(s.wanted.colour)
    expect(s.weight, 'active row weight').toBe(s.wanted.weight)
  })
  await attempt('inactive work row', async () => {
    const s = await row('work').evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'color: var(--ink-secondary); font-weight: 400'
      el.appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return { colour: cs.color, weight: cs.fontWeight, wanted }
    })
    expect(s.colour, 'inactive row ink').toBe(s.wanted.colour)
    expect(s.weight, 'inactive row weight').toBe(s.wanted.weight)
  })
  await attempt('indented lab row', async () => {
    const paddingLeft = await row('lab').evaluate((el) => getComputedStyle(el).paddingLeft)
    expect(paddingLeft, 'indented row padding left').toBe('30px')
  })
  await attempt('waiting inbox badge', async () => {
    const badge = row('inbox').locator('.nav-badge')
    const s = await badge.evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'min-width: 20px; height: 18px; border-radius: var(--radius-9); background-color: var(--status-waiting); color: var(--ink-inverse); font-size: 11px; font-weight: 600'
      el.appendChild(probe)
      const wanted = {
        minWidth: getComputedStyle(probe).minWidth,
        height: getComputedStyle(probe).height,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        minWidth: cs.minWidth,
        height: cs.height,
        radius: cs.borderTopLeftRadius,
        bg: cs.backgroundColor,
        colour: cs.color,
        size: cs.fontSize,
        weight: cs.fontWeight,
        wanted,
      }
    })
    expect(s.minWidth, 'badge min width').toBe(s.wanted.minWidth)
    expect(s.height, 'badge height').toBe(s.wanted.height)
    expect(s.radius, 'badge radius').toBe(s.wanted.radius)
    expect(s.bg, 'waiting badge ground').toBe(s.wanted.bg)
    expect(s.colour, 'waiting badge text').toBe(s.wanted.colour)
    expect(s.size, 'badge font size').toBe(s.wanted.size)
    expect(s.weight, 'badge weight').toBe(s.wanted.weight)
  })
}

async function agentsOnline(page: Page, attempt: Attempt): Promise<void> {
  // P:60-63 — the square marker and the muted count.
  const control = page.locator(sid('agents-online'))
  await attempt('square marker', async () => {
    const square = control.locator('.online-square')
    await expect(square).toBeVisible()
    await expect(control).not.toContainText('●')
    const s = await square.evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'width: 7px; height: 7px; border-radius: var(--radius-2); background-color: var(--status-done)'
      el.appendChild(probe)
      const wanted = {
        width: getComputedStyle(probe).width,
        height: getComputedStyle(probe).height,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
      }
      probe.remove()
      return {
        width: parseFloat(cs.width),
        height: parseFloat(cs.height),
        radius: cs.borderTopLeftRadius,
        bg: cs.backgroundColor,
        wanted,
      }
    })
    expect(s.width, 'square width').toBe(7)
    expect(s.height, 'square height').toBe(7)
    expect(s.radius, 'square radius').toBe(s.wanted.radius)
    expect(s.bg, 'square ground').toBe(s.wanted.bg)
  })
  await attempt('text metrics', async () => {
    const s = await control.evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 11px; color: var(--ink-muted)'
      el.appendChild(probe)
      const wanted = {
        size: getComputedStyle(probe).fontSize,
        colour: getComputedStyle(probe).color,
      }
      probe.remove()
      return {
        text: el.textContent,
        size: cs.fontSize,
        colour: cs.color,
        paddingTop: cs.paddingTop,
        paddingLeft: cs.paddingLeft,
        wanted,
      }
    })
    expect(s.text, 'agents text').toContain('2 agents online')
    expect(s.size, 'agents text size').toBe(s.wanted.size)
    expect(s.colour, 'agents text colour').toBe(s.wanted.colour)
    expect(s.paddingTop, 'agents padding top').toBe('5px')
    expect(s.paddingLeft, 'agents padding left').toBe('10px')
  })
}

async function chatSearch(page: Page, attempt: Attempt): Promise<void> {
  // P:64-70 — the ⌕ icon and the input.
  const wrap = page.locator('.chat-search-wrap')
  await attempt('wrap margin and icon', async () => {
    const s = await wrap.evaluate((el) => {
      const cs = getComputedStyle(el)
      const icon = el.querySelector('.search-icon')
      return {
        top: cs.marginTop,
        bottom: cs.marginBottom,
        icon: icon?.textContent ?? '',
      }
    })
    expect(s.top, 'search margin top').toBe('12px')
    expect(s.bottom, 'search margin bottom').toBe('4px')
    expect(s.icon, 'search icon glyph').toBe('⌕')
  })
  await attempt('input metrics', async () => {
    const s = await wrap.locator('.chat-search').evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding-top: 7px; padding-right: 10px; padding-bottom: 7px; padding-left: 28px; border-radius: var(--radius-md); border-top-color: var(--line); background-color: var(--ground-canvas); font-size: 13px'
      // a probe inside a form control is not rendered; hang it off the
      // control's parent so the declaration resolves
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        top: getComputedStyle(probe).paddingTop,
        right: getComputedStyle(probe).paddingRight,
        bottom: getComputedStyle(probe).paddingBottom,
        left: getComputedStyle(probe).paddingLeft,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        bg: getComputedStyle(probe).backgroundColor,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        placeholder: (el as HTMLInputElement).placeholder,
        top: cs.paddingTop,
        right: cs.paddingRight,
        bottom: cs.paddingBottom,
        left: cs.paddingLeft,
        radius: cs.borderTopLeftRadius,
        border: cs.borderTopColor,
        bg: cs.backgroundColor,
        size: cs.fontSize,
        wanted,
      }
    })
    expect(s.placeholder, 'search placeholder').toBe('Search chats…')
    expect(s.top, 'search padding top').toBe(s.wanted.top)
    expect(s.right, 'search padding right').toBe(s.wanted.right)
    expect(s.bottom, 'search padding bottom').toBe(s.wanted.bottom)
    expect(s.left, 'search padding left').toBe(s.wanted.left)
    expect(s.radius, 'search radius').toBe(s.wanted.radius)
    expect(s.border, 'search border').toBe(s.wanted.border)
    expect(s.bg, 'search ground').toBe(s.wanted.bg)
    expect(s.size, 'search font size').toBe(s.wanted.size)
  })
}

async function chatGroups(page: Page, attempt: Attempt): Promise<void> {
  // P:71-90 — group titles with counts, rows, the you pill.
  await attempt('pinned group renders when no query is active', async () => {
    await expect(page.locator('[data-testid="chat-group-pinned"]')).toBeVisible()
    await expect(page.locator('[data-testid="chat-group-pinned"] .chat-empty')).toHaveText(
      'Pin a chat from its header',
    )
  })
  const title = page.locator('[data-testid="chat-group-today"] .chat-group-title')
  await attempt('today title metrics and count', async () => {
    const s = await title.evaluate((el) => {
      const cs = getComputedStyle(el)
      const count = el.querySelector('.chat-group-count')
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 14px 10px 4px; font-size: 12px; font-weight: 500; color: var(--ink-muted); font-family: var(--font-mono)'
      el.appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
        colour: getComputedStyle(probe).color,
        family: getComputedStyle(probe).fontFamily,
      }
      probe.remove()
      return {
        text: el.textContent,
        padding: cs.padding,
        size: cs.fontSize,
        weight: cs.fontWeight,
        colour: cs.color,
        countFamily: count ? getComputedStyle(count).fontFamily : '',
        wanted,
      }
    })
    expect(s.text, 'today title carries its label').toContain('Today')
    expect(s.text, 'today title carries its count').toContain('2')
    // "not uppercase" is the CSS transform, not the label text: 'Today' is
    // the label and must not be visually uppercased.
    await resolvesTo(title, 'text-transform', 'none')
    expect(s.padding, 'title padding').toBe(s.wanted.padding)
    expect(s.size, 'title size').toBe(s.wanted.size)
    expect(s.weight, 'title weight').toBe(s.wanted.weight)
    expect(s.colour, 'title colour').toBe(s.wanted.colour)
    expect(s.countFamily, 'count family').toBe(s.wanted.family)
  })
  const row = page.locator('[data-testid="chat-row-t_needs"]')
  await attempt('row metrics', async () => {
    const s = await row.evaluate((el) => {
      const cs = getComputedStyle(el)
      const pip = el.querySelector('.cmp-status-pip')
      const title = el.querySelector('.chat-title')
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-radius: var(--radius-md); font-size: 13px; color: var(--ink-primary)'
      el.appendChild(probe)
      const wanted = {
        radius: getComputedStyle(probe).borderTopLeftRadius,
        size: getComputedStyle(probe).fontSize,
        colour: getComputedStyle(probe).color,
      }
      probe.remove()
      return {
        top: cs.paddingTop,
        left: cs.paddingLeft,
        gap: cs.gap,
        radius: cs.borderTopLeftRadius,
        pipWidth: pip ? parseFloat(getComputedStyle(pip).width) : 0,
        titleSize: title ? getComputedStyle(title).fontSize : '',
        titleColour: title ? getComputedStyle(title).color : '',
        wanted,
      }
    })
    expect(s.top, 'row padding top').toBe('6px')
    expect(s.left, 'row padding left').toBe('10px')
    expect(s.gap, 'row gap').toBe('10px')
    expect(s.radius, 'row radius').toBe('8px')
    expect(s.pipWidth, 'row pip is an 8px dot').toBe(8)
    expect(s.titleSize, 'row title size').toBe(s.wanted.size)
    expect(s.titleColour, 'row title colour').toBe(s.wanted.colour)
  })
  await attempt('you pill', async () => {
    const pill = row.locator('.you-badge')
    const s = await pill.evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 0 6px; border-radius: var(--radius-md); background-color: var(--status-waiting-tint); color: var(--status-waiting); font-size: 10.5px; font-weight: 600'
      el.appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        padding: cs.padding,
        radius: cs.borderTopLeftRadius,
        bg: cs.backgroundColor,
        colour: cs.color,
        size: cs.fontSize,
        weight: cs.fontWeight,
        wanted,
      }
    })
    expect(s.padding, 'you pill padding').toBe(s.wanted.padding)
    expect(s.radius, 'you pill radius').toBe(s.wanted.radius)
    expect(s.bg, 'you pill ground').toBe(s.wanted.bg)
    expect(s.colour, 'you pill text').toBe(s.wanted.colour)
    expect(s.size, 'you pill size').toBe(s.wanted.size)
    expect(s.weight, 'you pill weight').toBe(s.wanted.weight)
  })
}

async function footer(page: Page, attempt: Attempt): Promise<void> {
  // P:91-97 — the project squares, all/new, gear, theme.
  const footer = page.locator('.sidebar-footer')
  const footerStyle = await footer.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.borderTopColor = 'var(--line)'
    el.appendChild(probe)
    const borderWanted = getComputedStyle(probe).borderTopColor
    probe.remove()
    return {
      borderTopWidth: s.borderTopWidth,
      borderTopColour: s.borderTopColor,
      paddingTop: s.paddingTop,
      paddingLeft: s.paddingLeft,
      paddingBottom: s.paddingBottom,
      gap: s.gap,
      borderWanted,
    }
  })
  await attempt('footer chrome', async () => {
    expect(footerStyle.borderTopWidth, 'footer top border width').toBe('1px')
    expect(footerStyle.borderTopColour, 'footer top border colour').toBe(footerStyle.borderWanted)
    expect(footerStyle.paddingTop, 'footer padding top').toBe('10px')
    expect(footerStyle.paddingLeft, 'footer padding left').toBe('4px')
    expect(footerStyle.paddingBottom, 'footer padding bottom').toBe('8px')
    expect(footerStyle.gap, 'footer gap').toBe('6px')
  })
  const square = page.locator(sid('project-icon-prj_billing_01'))
  await attempt('selecting Billing makes its square current', async () => {
    await page.locator(sid('project-switcher')).click()
    await page
      .locator(`${sid('project-menu')} [data-testid="project-option"]`)
      .first()
      .click()
    await expect(square).toHaveClass(/is-current/)
  })
  await attempt('project square metrics', async () => {
    const s = await square.evaluate((el) => {
      const cs = getComputedStyle(el)
      return {
        width: parseFloat(cs.width),
        height: parseFloat(cs.height),
        radius: cs.borderTopLeftRadius,
        size: cs.fontSize,
        weight: cs.fontWeight,
      }
    })
    expect(s.width, 'project square width').toBe(30)
    expect(s.height, 'project square height').toBe(30)
    expect(s.radius, 'project square radius').toBe('8px')
    expect(s.size, 'project square initial size').toBe('12px')
    expect(s.weight, 'project square initial weight').toBe('700')
    await expect(square).toHaveText('B')
  })
  await attempt('current square ring', async () => {
    await resolvesTo(square, 'box-shadow', 'inset 0 0 0 1.5px var(--ink-primary)')
  })
  await attempt('all and new squares', async () => {
    await expect(page.locator(sid('project-icon-all'))).toHaveText('∗')
    const plus = page.locator(sid('project-icon-new'))
    await expect(plus).toHaveText('+')
    expect(await plus.evaluate((el) => getComputedStyle(el).borderTopStyle)).toBe('dashed')
  })
  await attempt('gear button', async () => {
    const gear = page.locator(sid('sidebar-settings'))
    await expect(gear).toHaveText('⚙')
    const s = await gear.evaluate((el) => ({
      width: parseFloat(getComputedStyle(el).width),
      height: parseFloat(getComputedStyle(el).height),
      label: el.getAttribute('aria-label') ?? '',
      title: el.getAttribute('title') ?? '',
    }))
    expect(s.width, 'gear width').toBe(30)
    expect(s.height, 'gear height').toBe(30)
    expect(s.label, 'gear aria-label').toBe('Instance settings')
    expect(s.title, 'gear title').toBe('Instance settings')
  })
  await attempt('theme button', async () => {
    const theme = page.locator(sid('sidebar-theme-toggle'))
    await expect(theme).toHaveText('☾')
    await expect(theme).toHaveAttribute('aria-label', 'Switch to light theme')
    const box = await theme.boundingBox()
    expect(box?.width, 'theme button width').toBe(30)
    expect(box?.height, 'theme button height').toBe(30)
  })
}

const SWEEPS: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the shell chrome', shellChrome],
  ['the switcher face', switcherFace],
  ['the project menu', projectMenu],
  ['the nav rows', navRows],
  ['the agents online control', agentsOnline],
  ['the chat search', chatSearch],
  ['the chat groups and rows', chatGroups],
  ['the footer', footer],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of SWEEPS) {
    test(`sidebar: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openScreen(page, '/', { app: 'dashboard', theme, scenario: sidebar })
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'sidebar gaps').toEqual([])
    })
  }
}
