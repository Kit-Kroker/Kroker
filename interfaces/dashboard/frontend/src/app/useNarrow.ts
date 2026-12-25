import { onUnmounted, ref, type Ref } from 'vue'

/** NFR-P7-13, D3: below 1280px the side panels give their room to the centre. */
export const NARROW_QUERY = '(max-width: 1279px)'

export function useNarrow(): Ref<boolean> {
  const media = window.matchMedia?.(NARROW_QUERY)
  const narrow = ref(media?.matches ?? false)
  const follow = (e: { matches: boolean }) => {
    narrow.value = e.matches
  }
  media?.addEventListener('change', follow)
  onUnmounted(() => media?.removeEventListener('change', follow))
  return narrow
}
