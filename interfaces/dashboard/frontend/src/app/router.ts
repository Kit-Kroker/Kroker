import { createRouter, createWebHashHistory } from 'vue-router'
import FleetView from '../features/fleet/FleetView.vue'
import InboxView from '../features/inbox/InboxView.vue'
import P7InboxView from '../features/inbox/P7InboxView.vue'
import HomeView from '../features/home/HomeView.vue'
import WorkView from '../features/work/WorkView.vue'
import ChatView from '../features/chat/ChatView.vue'
import P7RunView from '../features/run/P7RunView.vue'
import ArtifactsView from '../features/artifacts/ArtifactsView.vue'
import BrainView from '../features/brain/BrainView.vue'
import ConnectedAgentsView from '../features/agents/ConnectedAgentsView.vue'
import RunPage from './RunPage.vue'
import BoardTab from '../features/board/BoardTab.vue'
import GraphsView from '../features/graphs/GraphsView.vue'
import DesignView from '../features/graphs/DesignView.vue'
import CompareView from '../features/compare/CompareView.vue'
import InterfacesView from '../features/interfaces/InterfacesView.vue'
import SettingsView from '../features/settings/SettingsView.vue'
import PlaceholderView from '../features/placeholder/PlaceholderView.vue'
import SignInView from './SignInView.vue'
import { API_MODE, api } from '../api/client'

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'fleet', component: API_MODE === 'mock' ? FleetView : HomeView },
    { path: '/inbox', name: 'inbox', component: API_MODE === 'mock' ? InboxView : P7InboxView },
    // 018 T072 (S10): /compare is the v5 benchmark view (arms × graphs +
    // the rework heatmap).
    { path: '/compare', name: 'compare', component: CompareView },
    // 018 T079 (S12): /interfaces is the harness containment matrix.
    { path: '/interfaces', name: 'interfaces', component: InterfacesView },
    {
      path: '/runs/:id',
      name: 'run',
      // R-13: the route component is the composition-only RunPage under mock,
      // and P7RunView under the P7 v14 console.
      component: API_MODE === 'mock' ? RunPage : P7RunView,
      // R-4: the active tab travels as ?tab= and the rail section as ?rail=;
      // delivered as props only when the query carries a string. Replace,
      // never push, on switches.
      props: (r) => ({
        id: r.params.id as string,
        ...(typeof r.query.tab === 'string' ? { tab: r.query.tab } : {}),
        ...(typeof r.query.rail === 'string' ? { rail: r.query.rail } : {}),
      }),
    },
    // 018 T061 (S8): /graphs is the v5 catalog (cards + the PipelineConfig
    // panel). 018 T063: the query forms redirect onto the Design route —
    // ?sha=X lands on /graphs/X; ?from=run:ID resolves the run's pinned
    // sha first, so Design opens with the run copy loaded at its sha.
    {
      path: '/graphs',
      name: 'graphs',
      component: GraphsView,
      async beforeEnter(to) {
        const sha = to.query.sha
        if (typeof sha === 'string' && sha) return { path: `/graphs/${sha}`, replace: true }
        const from = to.query.from
        if (typeof from === 'string' && from.startsWith('run:')) {
          try {
            const res = await api.getRunGraph(from.slice(4))
            if (res.kind === 'graph' && res.sha) {
              return { path: `/graphs/${res.sha}`, query: { from }, replace: true }
            }
          } catch {
            /* fall through to the catalog */
          }
        }
        return true
      },
    },
    // 018 T063 (S9): Design on the shared canvas.
    { path: '/graphs/:sha', name: 'design', component: DesignView, props: true },
    {
      // 018 T054 (S7): the full Agent Board. BoardTab with its back link;
      // the run's row supplies the project key (BoardTab resolves it).
      path: '/runs/:id/board',
      name: 'run-board',
      component: BoardTab,
      props: (r) => ({ runId: r.params.id as string, back: true }),
    },
    { path: '/signin', name: 'signin', component: SignInView },
    { path: '/settings/:section?', name: 'settings', component: SettingsView },
    {
      path: '/home',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/work',
      name: 'work',
      component: WorkView,
    },
    {
      path: '/chat/:id?',
      name: 'chat',
      component: ChatView,
    },
    {
      path: '/artifacts',
      name: 'artifacts',
      component: ArtifactsView,
    },
    {
      path: '/brain',
      name: 'brain',
      component: BrainView,
    },
    {
      path: '/factory',
      name: 'factory',
      component: ConnectedAgentsView,
    },
    {
      path: '/lab',
      name: 'lab',
      component: PlaceholderView,
      props: { title: 'Lab', stage: 'FE-6' },
    },
    {
      path: '/automations',
      name: 'automations',
      component: PlaceholderView,
      props: { title: 'Automations', stage: 'FE-6' },
    },
    {
      path: '/metrics',
      name: 'metrics',
      component: PlaceholderView,
      props: { title: 'Metrics', stage: 'FE-6' },
    },
  ],
})
