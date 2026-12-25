import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../api/msw.node'
import { useAuthStore } from './auth.store'
import { router } from './router'
import P7Shell from './P7Shell.vue'

// T2203 W4: the shell's responsive navigation (NFR-P7-13, D3). At 1280 and
// up the sidebar sits in flow at 260px with no toggle; below 1280 the main
// area starts at x=0, a toggle opens the sidebar as a drawer over the page
// with a backdrop, Escape / backdrop / following a nav link each close it,
// focus returns to the toggle on Escape and backdrop, a closed drawer's
// links are not focusable, and widening restores the in-flow sidebar.
// Production reads matchMedia('(max-width: 1279px)'); these specs mock it.

const server = useMswServer()

interface MediaQuery {
  matches: boolean
  media: string
  onchange: ((e: { matches: boolean }) => void) | null
  addEventListener: (type: string, cb: (e: { matches: boolean }) => void) => void
  removeEventListener: (type: string, cb: (e: { matches: boolean }) => void) => void
  addListener: (cb: (e: { matches: boolean }) => void) => void
  removeListener: (cb: (e: { matches: boolean }) => void) => void
  dispatchEvent: () => boolean
}

function installMedia() {
  const listeners = new Set<(e: { matches: boolean }) => void>()
  const state = { current: false }
  window.matchMedia = ((query: string) => {
    const mq: MediaQuery = {
      matches: state.current,
      media: query,
      onchange: null,
      addEventListener: (_type, cb) => listeners.add(cb),
      removeEventListener: (_type, cb) => listeners.delete(cb),
      addListener: (cb) => listeners.add(cb),
      removeListener: (cb) => listeners.delete(cb),
      dispatchEvent: () => false,
    }
    return mq
  }) as unknown as typeof window.matchMedia
  return {
    flip(next: boolean) {
      state.current = next
      for (const cb of listeners) cb({ matches: next })
    },
  }
}

const realMatchMedia = window.matchMedia

async function seedAndMount() {
  server.use(
    http.get('*/api/v1/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
        projects: [
          {
            project: { id: 'prj_billing_01', name: 'Billing' },
            description: 'Billing',
            role: 'tech_lead',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
    http.get('*/api/v1/company', () => HttpResponse.json({ id: 'cmp_1', name: 'Acme' })),
    http.get('*/api/v1/agent-connections', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], page: { next_cursor: null } })),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  await router.push('/home')
  await router.isReady()
  const w = mount(P7Shell, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return w
}

describe('P7Shell widths (T2203 W4)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.matchMedia = realMatchMedia
  })

  it('wide: the sidebar sits in flow and there is no toggle', async () => {
    installMedia().flip(false)
    const w = await seedAndMount()
    const aside = w.get('aside.cmp-console-sidebar')
    expect(aside.exists()).toBe(true)
    expect(aside.element.style.width).not.toBe('0px')
    expect(aside.attributes('aria-hidden')).toBeUndefined()
    expect(w.find('[data-testid="shell-nav-toggle"]').exists()).toBe(false)
    expect(w.find('[data-testid="shell-nav-backdrop"]').exists()).toBe(false)
    // in flow: the sidebar links stay focusable
    const link = w.get('[data-testid="sidebar-nav-inbox"]').element as HTMLElement
    expect(link.tabIndex).not.toBe(-1)
    w.unmount()
  })

  it('narrow: the toggle shows, the drawer opens and closes through Escape with focus return', async () => {
    const media = installMedia()
    media.flip(true)
    const w = await seedAndMount()
    const toggle = w.get('[data-testid="shell-nav-toggle"]')
    expect(toggle.attributes('aria-label')).toBe('Open navigation')
    expect(toggle.attributes('aria-expanded')).toBe('false')

    await toggle.trigger('click')
    await flushPromises()
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(w.get('[data-testid="shell-nav-backdrop"]').exists()).toBe(true)
    const link = w.get('[data-testid="sidebar-nav-inbox"]').element as HTMLElement
    expect(link.tabIndex).not.toBe(-1)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(w.find('[data-testid="shell-nav-backdrop"]').exists()).toBe(false)
    const closed = w.get('[data-testid="sidebar-nav-inbox"]').element as HTMLElement
    expect(closed.tabIndex === -1 || closed.closest('[aria-hidden="true"], [inert]')).toBeTruthy()
    expect(document.activeElement).toBe(toggle.element)
    w.unmount()
  })

  it('narrow: the backdrop closes the drawer and focus returns to the toggle', async () => {
    const media = installMedia()
    media.flip(true)
    const w = await seedAndMount()
    const toggle = w.get('[data-testid="shell-nav-toggle"]')
    await toggle.trigger('click')
    await flushPromises()
    await w.get('[data-testid="shell-nav-backdrop"]').trigger('click')
    await flushPromises()
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(toggle.element)
    w.unmount()
  })

  it('narrow: following a nav link closes the drawer', async () => {
    const media = installMedia()
    media.flip(true)
    const w = await seedAndMount()
    await w.get('[data-testid="shell-nav-toggle"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="sidebar-nav-inbox"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="shell-nav-toggle"]').attributes('aria-expanded')).toBe('false')
    expect(router.currentRoute.value.path).toBe('/inbox')
    w.unmount()
  })

  it('narrow: widening the window restores the in-flow sidebar', async () => {
    const media = installMedia()
    media.flip(true)
    const w = await seedAndMount()
    const toggle = w.get('[data-testid="shell-nav-toggle"]')
    await toggle.trigger('click')
    await flushPromises()
    media.flip(false)
    await flushPromises()
    expect(w.find('[data-testid="shell-nav-toggle"]').exists()).toBe(false)
    expect(w.get('aside.cmp-console-sidebar').attributes('aria-hidden')).toBeUndefined()
    const link = w.get('[data-testid="sidebar-nav-inbox"]').element as HTMLElement
    expect(link.tabIndex).not.toBe(-1)
    w.unmount()
  })

  it('narrow: a shortcut overlay or a same-route link closes the drawer too', async () => {
    installMedia().flip(true)
    const w = await seedAndMount()
    const toggle = w.get('[data-testid="shell-nav-toggle"]')
    await toggle.trigger('click')
    await flushPromises()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
    await flushPromises()
    expect(toggle.attributes('aria-expanded')).toBe('false')

    await toggle.trigger('click')
    await flushPromises()
    await w.get('[data-testid="new-chat"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/home')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    w.unmount()
  })
})
