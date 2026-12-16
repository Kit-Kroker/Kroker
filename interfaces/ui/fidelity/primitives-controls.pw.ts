import { expect, test, type Locator, type Page } from '@playwright/test'
import { expectBox, openScreen } from './harness'

// T1302: controls (v14 §0 composer/settings chrome). The numbers come from
// the frozen citations below — never from the prototype file. Colours are
// asserted in BOTH themes against the resolved token; paddings, radii and
// font sizes are asserted here only (fidelity is the only tier allowed to
// assert pixel geometry). Failures collect instead of short-circuiting, so
// one missing rule cannot mask the rest.

const at = (component: string, profile: string) => `#showcase-${component}-${profile}`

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
        problems.push(`${what}: ${(e as Error).message.split('\n')[0]}`)
      }
    },
  }
}

async function buttons(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  const button = (profile: string) => page.locator(`${at('button', profile)} .cmp-button`)

  // P:796, 2080, 1691 — variant faces (md unless noted). The ghost border is
  // the transparent keyword, not a token.
  const variants: Array<[string, string, string, string]> = [
    // profile, background declaration, border declaration, text declaration
    ['primary', 'var(--ink-primary)', 'var(--ink-primary)', 'var(--ink-inverse)'],
    ['secondary', 'transparent', 'var(--line-strong)', 'var(--ink-primary)'],
    ['ghost', 'transparent', 'transparent', 'var(--ink-secondary)'],
    ['danger', 'transparent', 'var(--line-strong)', 'var(--status-failed)'],
  ]
  for (const [profile, bgDecl, borderDecl, textDecl] of variants) {
    await attempt(`${profile} background`, () =>
      resolvesTo(button(profile), 'background-color', bgDecl),
    )
    await attempt(`${profile} border`, () =>
      resolvesTo(button(profile), 'border-top-color', borderDecl),
    )
    await attempt(`${profile} text`, () => resolvesTo(button(profile), 'color', textDecl))
  }
  // P:796 — md: padding 6px 13px, radius-7, 13px/500.
  const md = await button('primary').evaluate((el) => {
    const s = getComputedStyle(el)
    return {
      top: s.paddingTop,
      left: s.paddingLeft,
      radius: s.borderTopLeftRadius,
      size: s.fontSize,
      weight: s.fontWeight,
    }
  })
  await attempt('md metrics', async () => {
    expect(md.top, 'md padding top').toBe('6px')
    expect(md.left, 'md padding left').toBe('13px')
    expect(md.radius, 'md radius').toBe('7px')
    expect(md.size, 'md font size').toBe('13px')
    expect(md.weight, 'md font weight').toBe('500')
  })
  // P:2080 — sm: padding 4px 10px, radius-6, 11px.
  const sm = await button('small').evaluate((el) => {
    const s = getComputedStyle(el)
    return {
      top: s.paddingTop,
      left: s.paddingLeft,
      radius: s.borderTopLeftRadius,
      size: s.fontSize,
    }
  })
  await attempt('sm metrics', async () => {
    expect(sm.top, 'sm padding top').toBe('4px')
    expect(sm.left, 'sm padding left').toBe('10px')
    expect(sm.radius, 'sm radius').toBe('6px')
    expect(sm.size, 'sm font size').toBe('11px')
  })
  // P:1691 — lg: padding 9px 16px, radius-md, 13.5px.
  const lg = await button('large').evaluate((el) => {
    const s = getComputedStyle(el)
    return {
      top: s.paddingTop,
      left: s.paddingLeft,
      radius: s.borderTopLeftRadius,
      size: s.fontSize,
    }
  })
  await attempt('lg metrics', async () => {
    expect(lg.top, 'lg padding top').toBe('9px')
    expect(lg.left, 'lg padding left').toBe('16px')
    expect(lg.radius, 'lg radius').toBe('8px')
    expect(lg.size, 'lg font size').toBe('13.5px')
  })
  // P:731 — pill: padding 5px 11px, radius-md, line-strong border on
  // ground-shell, ink-secondary text, 12px.
  const pill = await button('pill').evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText =
      'border-top-color: var(--line-strong); background-color: var(--ground-shell); color: var(--ink-secondary)'
    el.appendChild(probe)
    const border = getComputedStyle(probe).borderTopColor
    const bg = getComputedStyle(probe).backgroundColor
    const text = getComputedStyle(probe).color
    probe.remove()
    return {
      top: s.paddingTop,
      left: s.paddingLeft,
      radius: s.borderTopLeftRadius,
      size: s.fontSize,
      border: s.borderTopColor,
      bg: s.backgroundColor,
      text: s.color,
      borderWanted: border,
      bgWanted: bg,
      textWanted: text,
    }
  })
  await attempt('pill metrics', async () => {
    expect(pill.top, 'pill padding top').toBe('5px')
    expect(pill.left, 'pill padding left').toBe('11px')
    expect(pill.radius, 'pill radius').toBe('8px')
    expect(pill.size, 'pill font size').toBe('12px')
    expect(pill.border, 'pill border').toBe(pill.borderWanted)
    expect(pill.bg, 'pill background').toBe(pill.bgWanted)
    expect(pill.text, 'pill text').toBe(pill.textWanted)
  })
  // P:742, 811, 4647 — send: 34x34 round, borderless, 15px/700.
  const send = button('send')
  await attempt('send box', async () => {
    await expectBox(send, { width: 34, height: 34 })
  })
  await attempt('send metrics', async () => {
    const s = await send.evaluate((el) => {
      const cs = getComputedStyle(el)
      return {
        radius: parseFloat(cs.borderTopLeftRadius),
        size: cs.fontSize,
        weight: cs.fontWeight,
        border: cs.borderTopWidth,
      }
    })
    expect(s.radius, 'send is round').toBeGreaterThanOrEqual(17)
    expect(s.size, 'send font size').toBe('15px')
    expect(s.weight, 'send font weight').toBe('700')
    expect(s.border, 'send has no border').toBe('0px')
  })
  await attempt('send colours', async () => {
    await resolvesTo(send, 'background-color', 'var(--ink-primary)')
    await resolvesTo(send, 'color', 'var(--ink-inverse)')
  })
  // P:4364 — disabled: send keeps full opacity in muted ink on a strong
  // line; every other variant dims to 0.45.
  await attempt('send disabled', async () => {
    const s = await button('send-disabled').evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'background-color: var(--line-strong); color: var(--ink-muted)'
      el.appendChild(probe)
      const bg = getComputedStyle(probe).backgroundColor
      const text = getComputedStyle(probe).color
      probe.remove()
      return {
        opacity: cs.opacity,
        bg: cs.backgroundColor,
        text: cs.color,
        bgWanted: bg,
        textWanted: text,
      }
    })
    expect(s.opacity, 'send disabled opacity').toBe('1')
    expect(s.bg, 'send disabled background').toBe(s.bgWanted)
    expect(s.text, 'send disabled text').toBe(s.textWanted)
  })
  await attempt('standard disabled opacity', async () => {
    const opacity = await button('disabled').evaluate((el) => getComputedStyle(el).opacity)
    expect(opacity, 'standard disabled opacity').toBe('0.45')
  })
  expect(problems, 'button gaps').toEqual([])
}

async function segmented(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:2027-2028, 4664 — container and segments.
  const container = page.locator(`${at('segmented_control', 'mode')} .cmp-segmented-control`)
  const box = await container.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText = 'border-top-color: var(--line); background-color: var(--ground-raised)'
    el.appendChild(probe)
    const border = getComputedStyle(probe).borderTopColor
    const bg = getComputedStyle(probe).backgroundColor
    probe.remove()
    return {
      padding: s.padding,
      gap: s.gap,
      radius: s.borderTopLeftRadius,
      border: s.borderTopColor,
      bg: s.backgroundColor,
      borderWanted: border,
      bgWanted: bg,
    }
  })
  await attempt('container metrics', async () => {
    expect(box.padding, 'container padding').toBe('3px')
    expect(box.gap, 'container gap').toBe('2px')
    expect(box.radius, 'container radius').toBe('9px')
    expect(box.border, 'container border').toBe(box.borderWanted)
    expect(box.bg, 'container background').toBe(box.bgWanted)
  })
  const segment = container.locator('[data-testid="segment-observe"]')
  const metrics = await segment.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText = 'background-color: var(--ink-primary); color: var(--ink-inverse)'
    el.appendChild(probe)
    const bg = getComputedStyle(probe).backgroundColor
    const text = getComputedStyle(probe).color
    probe.remove()
    return {
      top: s.paddingTop,
      left: s.paddingLeft,
      radius: s.borderTopLeftRadius,
      size: s.fontSize,
      weight: s.fontWeight,
      bg: s.backgroundColor,
      text: s.color,
      bgWanted: bg,
      textWanted: text,
    }
  })
  await attempt('segment metrics', async () => {
    expect(metrics.top, 'segment padding top').toBe('6px')
    expect(metrics.left, 'segment padding left').toBe('12px')
    expect(metrics.radius, 'segment radius').toBe('6px')
    expect(metrics.size, 'segment font size').toBe('13px')
    expect(metrics.weight, 'segment font weight').toBe('500')
  })
  await attempt('selected segment colours', async () => {
    expect(metrics.bg, 'selected fill').toBe(metrics.bgWanted)
    expect(metrics.text, 'selected text').toBe(metrics.textWanted)
  })
  expect(problems, 'segmented control gaps').toEqual([])
}

async function filterChips(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:1518, 4940 — chip metrics and state colours.
  const chipStyle = async (profile: string) =>
    page.locator(`${at('filter_chip', profile)} [data-testid="filter-chip"]`).evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        top: s.paddingTop,
        left: s.paddingLeft,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        bg: s.backgroundColor,
        text: s.color,
        opacity: s.opacity,
      }
    })
  const unselected = await chipStyle('unselected')
  await attempt('unselected metrics', async () => {
    expect(unselected.top, 'chip padding top').toBe('4px')
    expect(unselected.left, 'chip padding left').toBe('10px')
    expect(unselected.radius, 'chip radius').toBe('14px')
    expect(unselected.opacity, 'unselected opacity').toBe('1')
  })
  await attempt('unselected colours', async () => {
    await resolvesTo(
      page.locator(`${at('filter_chip', 'unselected')} [data-testid="filter-chip"]`),
      'border-top-color',
      'var(--line-strong)',
    )
    await resolvesTo(
      page.locator(`${at('filter_chip', 'unselected')} [data-testid="filter-chip"]`),
      'color',
      'var(--ink-secondary)',
    )
  })
  await attempt('selected colours', async () => {
    const selected = page.locator(`${at('filter_chip', 'selected')} [data-testid="filter-chip"]`)
    await resolvesTo(selected, 'background-color', 'var(--ink-primary)')
    await resolvesTo(selected, 'border-top-color', 'var(--ink-primary)')
    await resolvesTo(selected, 'color', 'var(--ink-inverse)')
  })
  await attempt('disabled opacity', async () => {
    const opacity = await chipStyle('disabled')
    expect(opacity.opacity, 'disabled opacity').toBe('0.45')
  })
  expect(problems, 'filter chip gaps').toEqual([])
}

async function tabBars(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:1108-1109, 4757 — bar, tabs, counts.
  const bar = page.locator(`${at('tab_bar', 'run')} .cmp-tab-bar`)
  const barStyle = await bar.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.borderBottomColor = 'var(--line)'
    el.appendChild(probe)
    const borderWanted = getComputedStyle(probe).borderBottomColor
    probe.remove()
    return {
      background: s.backgroundColor,
      borderBottom: s.borderBottomColor,
      borderWanted,
      gap: s.gap,
      paddingLeft: s.paddingLeft,
      paddingRight: s.paddingRight,
    }
  })
  await attempt('bar metrics', async () => {
    expect(barStyle.background, 'bar background must be transparent').toBe('rgba(0, 0, 0, 0)')
    expect(barStyle.borderBottom, 'bar bottom border').toBe(barStyle.borderWanted)
    expect(barStyle.gap, 'bar gap').toBe('22px')
    expect(barStyle.paddingLeft, 'bar side padding').toBe('0px')
    expect(barStyle.paddingRight, 'bar side padding').toBe('0px')
  })
  const tab = (id: string) => page.locator(`${at('tab_bar', 'run')} [data-testid="tab-${id}"]`)
  const active = await tab('board').evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText = 'color: var(--ink-primary); border-bottom-color: var(--ink-primary)'
    el.appendChild(probe)
    const colour = getComputedStyle(probe).color
    const border = getComputedStyle(probe).borderBottomColor
    probe.remove()
    return {
      top: s.paddingTop,
      bottom: s.paddingBottom,
      size: s.fontSize,
      weight: s.fontWeight,
      colour: s.color,
      borderBottomWidth: s.borderBottomWidth,
      borderBottomColour: s.borderBottomColor,
      colourWanted: colour,
      borderWanted: border,
    }
  })
  await attempt('active tab metrics', async () => {
    expect(active.top, 'active tab padding top').toBe('0px')
    expect(active.bottom, 'active tab padding bottom').toBe('10px')
    expect(active.size, 'active tab font size').toBe('14px')
    expect(active.weight, 'active tab weight').toBe('600')
    expect(active.colour, 'active tab colour').toBe(active.colourWanted)
    expect(active.borderBottomWidth, 'active tab underline width').toBe('2px')
    expect(active.borderBottomColour, 'active tab underline colour').toBe(active.borderWanted)
  })
  const inactive = await tab('graph').evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.color = 'var(--ink-secondary)'
    el.appendChild(probe)
    const colour = getComputedStyle(probe).color
    probe.remove()
    return { weight: s.fontWeight, colour: s.color, colourWanted: colour }
  })
  await attempt('inactive tab metrics', async () => {
    expect(inactive.weight, 'inactive tab weight').toBe('400')
    expect(inactive.colour, 'inactive tab colour').toBe(inactive.colourWanted)
  })
  const count = await tab('gates')
    .locator('[data-testid="tab-count"]')
    .evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'font-family: var(--font-mono); color: var(--ink-muted); background-color: transparent'
      el.appendChild(probe)
      const familyWanted = getComputedStyle(probe).fontFamily
      const colourWanted = getComputedStyle(probe).color
      const transparentWanted = getComputedStyle(probe).backgroundColor
      probe.remove()
      return {
        family: s.fontFamily,
        size: parseFloat(s.fontSize),
        colour: s.color,
        background: s.backgroundColor,
        familyWanted,
        colourWanted,
        transparentWanted,
      }
    })
  await attempt('count metrics', async () => {
    expect(count.family, 'count family').toBe(count.familyWanted)
    expect(count.size, 'count font size').toBe(11)
    expect(count.colour, 'count colour').toBe(count.colourWanted)
    expect(count.background, 'count must have no pill background').toBe(count.transparentWanted)
  })
  expect(problems, 'tab bar gaps').toEqual([])
}

async function fields(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:2432 — label and controls.
  await attempt('label metrics', async () => {
    const label = await page.locator(`${at('field', 'with-hint')} .label`).evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 12px; font-weight: 400; color: var(--ink-secondary)'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const weightWanted = getComputedStyle(probe).fontWeight
      const colourWanted = getComputedStyle(probe).color
      probe.remove()
      return {
        size: s.fontSize,
        weight: s.fontWeight,
        colour: s.color,
        sizeWanted,
        weightWanted,
        colourWanted,
      }
    })
    expect(label.size, 'label font size').toBe(label.sizeWanted)
    expect(label.weight, 'label weight').toBe(label.weightWanted)
    expect(label.colour, 'label colour').toBe(label.colourWanted)
  })
  const control = async (
    profile: string,
    paddingTop: string,
    paddingLeft: string,
    radius: string,
  ) => {
    const got = await page
      .locator(`${at('field', profile)} [data-testid="field-control"]`)
      .evaluate((el) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        probe.style.cssText =
          'border-top-color: var(--line-strong); background-color: var(--ground-canvas)'
        // A probe inside a form control is not rendered; hang it off the
        // control's parent so the declaration resolves.
        ;(el.parentElement ?? document.body).appendChild(probe)
        const borderWanted = getComputedStyle(probe).borderTopColor
        const bgWanted = getComputedStyle(probe).backgroundColor
        probe.remove()
        return {
          top: s.paddingTop,
          left: s.paddingLeft,
          radius: s.borderTopLeftRadius,
          border: s.borderTopColor,
          bg: s.backgroundColor,
          size: s.fontSize,
          borderWanted,
          bgWanted,
        }
      })
    await attempt(`${profile} metrics`, async () => {
      expect(got.top, `${profile} padding top`).toBe(paddingTop)
      expect(got.left, `${profile} padding left`).toBe(paddingLeft)
      expect(got.radius, `${profile} radius`).toBe(radius)
      expect(got.border, `${profile} border`).toBe(got.borderWanted)
      expect(got.bg, `${profile} background`).toBe(got.bgWanted)
      expect(got.size, `${profile} font size`).toBe('13px')
    })
  }
  await control('single-line', '7px', '10px', '7px')
  await control('with-hint', '9px', '11px', '8px')
  expect(problems, 'field gaps').toEqual([])
}

async function switches(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:1995, 1199 — track, knob, colours.
  const registered = await page.locator(at('toggle_switch', 'on')).count()
  if (registered === 0) {
    problems.push('toggle_switch profiles are not registered yet (registry entry pending)')
    expect(problems, 'toggle switch gaps').toEqual([])
    return
  }
  const track = (profile: string) => page.locator(`${at('toggle_switch', profile)} .track`)
  const knob = (profile: string) => page.locator(`${at('toggle_switch', profile)} .knob`)
  await attempt('track box', async () => {
    await expectBox(track('on'), { width: 34, height: 20 })
  })
  await attempt('track radius', async () => {
    const radius = await track('on').evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
    expect(radius, 'track radius').toBe('10px')
  })
  await attempt('knob box', async () => {
    await expectBox(knob('on'), { width: 14, height: 14 })
  })
  await attempt('knob round', async () => {
    const radius = await knob('on').evaluate((el) =>
      parseFloat(getComputedStyle(el).borderTopLeftRadius),
    )
    const size = await knob('on').evaluate((el) => getComputedStyle(el).width)
    expect(radius, 'knob is round').toBeGreaterThanOrEqual(parseFloat(size) / 2)
  })
  const metrics = async (profile: string, on: boolean) => {
    const got = await page.locator(`${at('toggle_switch', profile)}`).evaluate((el, on) => {
      const trackEl = el.querySelector('.track')
      const knobEl = el.querySelector('.knob')
      const ts = trackEl ? getComputedStyle(trackEl) : null
      const ks = knobEl ? getComputedStyle(knobEl) : null
      const probe = document.createElement('div')
      probe.style.cssText = on
        ? 'background-color: var(--ink-primary); color: var(--ground-canvas)'
        : 'background-color: var(--line-strong); color: var(--ink-secondary)'
      el.appendChild(probe)
      const trackWanted = getComputedStyle(probe).backgroundColor
      const knobWanted = getComputedStyle(probe).color
      probe.remove()
      return {
        trackBg: ts?.backgroundColor ?? '',
        knobBg: ks?.backgroundColor ?? '',
        knobTop: ks?.top ?? '',
        knobLeft: ks?.left ?? '',
        trackWanted,
        knobWanted,
      }
    }, on)
    await attempt(`${profile} colours`, async () => {
      expect(got.trackBg, 'track background').toBe(got.trackWanted)
      expect(got.knobBg, 'knob background').toBe(got.knobWanted)
    })
    await attempt(`${profile} knob position`, async () => {
      expect(got.knobTop, 'knob top').toBe('3px')
      expect(got.knobLeft, 'knob left').toBe(on ? '17px' : '3px')
    })
  }
  await metrics('on', true)
  await metrics('off', false)
  expect(problems, 'toggle switch gaps').toEqual([])
}

async function menus(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P: project menu, lines ~44-50 — menu, items, label, desc, check.
  const menu = page.locator(`${at('toggle_menu', 'session')} .cmp-toggle-menu`)
  const menuStyle = await menu.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText =
      'border-top-color: var(--line-strong); background-color: var(--ground-raised)'
    el.appendChild(probe)
    const borderWanted = getComputedStyle(probe).borderTopColor
    const bgWanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return {
      radius: s.borderTopLeftRadius,
      padding: s.paddingTop,
      border: s.borderTopColor,
      bg: s.backgroundColor,
      borderWanted,
      bgWanted,
    }
  })
  await attempt('menu metrics', async () => {
    expect(menuStyle.radius, 'menu radius').toBe('10px')
    expect(menuStyle.padding, 'menu padding').toBe('6px')
    expect(menuStyle.border, 'menu border').toBe(menuStyle.borderWanted)
    expect(menuStyle.bg, 'menu background').toBe(menuStyle.bgWanted)
  })
  const item = menu.locator('[data-testid="toggle-item"]').first()
  const itemStyle = await item.evaluate((el) => {
    const s = getComputedStyle(el)
    return {
      radius: s.borderTopLeftRadius,
      top: s.paddingTop,
      left: s.paddingLeft,
      family: s.fontFamily,
    }
  })
  await attempt('item metrics', async () => {
    expect(itemStyle.radius, 'item radius').toBe('7px')
    expect(itemStyle.top, 'item padding top').toBe('7px')
    expect(itemStyle.left, 'item padding left').toBe('8px')
    expect(itemStyle.family, 'item family').toContain('sans')
  })
  await attempt('label metrics', async () => {
    const label = await item.locator('.label').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 13px; color: var(--ink-primary)'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const colourWanted = getComputedStyle(probe).color
      probe.remove()
      return { size: s.fontSize, colour: s.color, sizeWanted, colourWanted }
    })
    expect(label.size, 'label font size').toBe(label.sizeWanted)
    expect(label.colour, 'label colour').toBe(label.colourWanted)
  })
  await attempt('desc metrics', async () => {
    const desc = await item.locator('.desc').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 11px; color: var(--ink-muted)'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const colourWanted = getComputedStyle(probe).color
      probe.remove()
      return { size: s.fontSize, colour: s.color, sizeWanted, colourWanted }
    })
    expect(desc.size, 'desc font size').toBe(desc.sizeWanted)
    expect(desc.colour, 'desc colour').toBe(desc.colourWanted)
  })
  await attempt('check colour', async () => {
    await resolvesTo(item.locator('[data-testid="toggle-check"]'), 'color', 'var(--ink-primary)')
  })
  expect(problems, 'toggle menu gaps').toEqual([])
}

async function tags(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:1787 — tag metrics and tones.
  const tagStyle = async (profile: string) =>
    page.locator(`${at('tag', profile)} .cmp-tag`).evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        top: s.paddingTop,
        left: s.paddingLeft,
        radius: s.borderTopLeftRadius,
        size: s.fontSize,
        weight: s.fontWeight,
        border: s.borderTopColor,
        text: s.color,
        bg: s.backgroundColor,
        family: s.fontFamily,
      }
    })
  await attempt('neutral metrics', async () => {
    const neutral = await tagStyle('neutral')
    expect(neutral.top, 'tag padding top').toBe('1px')
    expect(neutral.left, 'tag padding left').toBe('6px')
    expect(neutral.radius, 'tag radius').toBe('4px')
    expect(neutral.size, 'tag font size').toBe('10.5px')
    expect(neutral.weight, 'tag weight').toBe('400')
    await resolvesTo(
      page.locator(`${at('tag', 'neutral')} .cmp-tag`),
      'border-top-color',
      'var(--line-strong)',
    )
    await resolvesTo(
      page.locator(`${at('tag', 'neutral')} .cmp-tag`),
      'color',
      'var(--ink-secondary)',
    )
  })
  await attempt('strong colours', async () => {
    await resolvesTo(
      page.locator(`${at('tag', 'strong')} .cmp-tag`),
      'background-color',
      'var(--ink-primary)',
    )
    await resolvesTo(page.locator(`${at('tag', 'strong')} .cmp-tag`), 'color', 'var(--ink-inverse)')
  })
  await attempt('mono family', async () => {
    const mono = await tagStyle('mono')
    expect(mono.family, 'mono family').toContain('IBM Plex Mono')
  })
  expect(problems, 'tag gaps').toEqual([])
}

const SWEEPS: Array<[string, (page: Page) => Promise<void>]> = [
  ['buttons', buttons],
  ['segmented controls', segmented],
  ['filter chips', filterChips],
  ['tab bars', tabBars],
  ['fields', fields],
  ['toggle switches', switches],
  ['toggle menus', menus],
  ['tags', tags],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of SWEEPS) {
    test(`controls: ${name} hold in the ${theme} theme`, async ({ page }) => {
      await openScreen(page, '/', { app: 'showcase', theme })
      await sweep(page)
    })
  }
}
