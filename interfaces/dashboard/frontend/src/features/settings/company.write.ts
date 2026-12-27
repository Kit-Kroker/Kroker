// One write at a time for the company pages: a refusal toasts the problem
// detail, a stale ETag re-reads.
import { ref } from 'vue'
import { useUiStore } from '../../app/ui.store'

type Result<T> = { data?: T; error?: unknown; response: Response }

export function useWrite() {
  const ui = useUiStore()
  const busy = ref(false)

  async function write<T>(
    call: () => Promise<Result<T>>,
    fallback: string,
    reload?: () => unknown,
  ): Promise<{ data?: T } | null> {
    if (busy.value) return null
    busy.value = true
    try {
      const { data, error, response } = await call()
      if (response.ok) return { data }
      if (response.status === 412) {
        ui.toast('Changed elsewhere. Reloaded.', 'failed')
        await reload?.()
      } else {
        ui.toast((error as { detail?: string } | undefined)?.detail ?? fallback, 'failed')
      }
    } catch {
      ui.toast(fallback, 'failed')
    } finally {
      busy.value = false
    }
    return null
  }

  return { busy, write }
}
