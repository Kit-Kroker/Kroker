import { describe, it, expect } from 'vitest'
import { router } from './router'

const SAMPLE_SHA = 'sha256:497efd86fd91928395e879ff72f3d9f4d6228eacbc6a8040168d2d2d58ab8360'

describe('the /graphs redirects', () => {
  it('/graphs?sha=X redirects to /graphs/X', async () => {
    await router.push(`/graphs?sha=${SAMPLE_SHA}`)
    await router.isReady()
    expect(router.currentRoute.value.path).toBe(`/graphs/${SAMPLE_SHA}`)
  })
})
