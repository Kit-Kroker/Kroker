import { createRouter, createWebHashHistory } from 'vue-router'
import P7InboxView from '../features/inbox/P7InboxView.vue'
import HomeView from '../features/home/HomeView.vue'
import WorkView from '../features/work/WorkView.vue'
import ChatView from '../features/chat/ChatView.vue'
import P7RunView from '../features/run/P7RunView.vue'
import ArtifactsView from '../features/artifacts/ArtifactsView.vue'
import BrainView from '../features/brain/BrainView.vue'
import FactoryPage from './FactoryPage.vue'
import GraphsView from '../features/graphs/GraphsView.vue'
import DesignView from '../features/graphs/DesignView.vue'
import CompareView from '../features/compare/CompareView.vue'
import InterfacesView from '../features/interfaces/InterfacesView.vue'
import SettingsView from '../features/settings/SettingsView.vue'
import LabView from '../features/lab/LabView.vue'
import AutomationsView from '../features/automations/AutomationsView.vue'
import MetricsView from '../features/metrics/MetricsView.vue'
import SignInView from './SignInView.vue'

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'home-root', component: HomeView },
    { path: '/home', name: 'home', component: HomeView },
    { path: '/inbox', name: 'inbox', component: P7InboxView },
    { path: '/work', name: 'work', component: WorkView },
    { path: '/chat/:id?', name: 'chat', component: ChatView },
    {
      path: '/runs/:id',
      name: 'run',
      component: P7RunView,
      props: (r) => ({
        id: r.params.id as string,
        ...(typeof r.query.tab === 'string' ? { tab: r.query.tab } : {}),
        ...(typeof r.query.rail === 'string' ? { rail: r.query.rail } : {}),
      }),
    },
    { path: '/artifacts', name: 'artifacts', component: ArtifactsView },
    { path: '/brain', name: 'brain', component: BrainView },
    { path: '/factory', name: 'factory', component: FactoryPage },
    { path: '/lab', name: 'lab', component: LabView },
    { path: '/automations', name: 'automations', component: AutomationsView },
    { path: '/metrics', name: 'metrics', component: MetricsView },
    { path: '/compare', name: 'compare', component: CompareView },
    { path: '/interfaces', name: 'interfaces', component: InterfacesView },
    {
      path: '/graphs',
      name: 'graphs',
      component: GraphsView,
      beforeEnter(to) {
        const sha = to.query.sha
        if (typeof sha === 'string' && sha) {
          return { path: `/graphs/${sha}`, replace: true }
        }
        return true
      },
    },
    { path: '/graphs/:sha', name: 'design', component: DesignView, props: true },
    { path: '/settings/:section?', name: 'settings', component: SettingsView },
    { path: '/signin', name: 'signin', component: SignInView },
  ],
})
