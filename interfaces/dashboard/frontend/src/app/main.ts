import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { router } from './router'
import '@kroker/ui/tokens/fonts.css'
import '@kroker/ui/tokens/tokens.css'
import './theme.css'

async function bootstrap(): Promise<void> {
  if (import.meta.env.VITE_API === 'msw') {
    const { startMswBrowser } = await import('../api/msw.browser')
    await startMswBrowser()
  }
  createApp(App).use(createPinia()).use(router).mount('#app')
}

void bootstrap()
