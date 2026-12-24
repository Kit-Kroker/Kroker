// Deterministic screen states for the fidelity specs (027 T1110). One file
// per screen; a spec passes `home[state]` to openScreen's `scenario`. Bodies
// are typed against the frozen contract, so a drifted fixture fails the
// typecheck. The data is made up here, shaped to fill what v14 shows.
//
// The dashboard imports are types only: no code crosses into @kroker/ui.
import type { paths } from '../../../dashboard/frontend/src/api/generated/control-plane/schema'

export type { Scenario } from '../../../dashboard/frontend/src/api/msw.scenario'

export type State = 'ok' | 'empty' | 'error' | 'busy'

/** The 200 body of a contract GET. */
export type Body<Path extends keyof paths> = paths[Path] extends {
  get: { responses: { 200: { content: { 'application/json': infer B } } } }
}
  ? B
  : never

export { home } from './home'
export { sidebar } from './sidebar'
export { palette } from './palette'
export { chat, chatCards } from './chat'
export { inbox } from './inbox'
export { work } from './work'
export { run } from './run'
export { design, DESIGN_SHA } from './design'
export { graphs } from './graphs'
export { compareScreens } from './compare'
export { artifacts } from './artifacts'
export { automationsOk } from './automations'
export { metricsOk } from './metrics'
export { settingsOk } from './settings'
export { settingsAccess } from './settings-access'
export { settingsCompany } from './settings-company'
export { settingsYou } from './settings-you'
export { swarmLeft } from './swarm-left'
export { swarmBoard } from './swarm-board'
export { brainDocs } from './brain-docs'
export { brainTabs } from './brain-tabs'
export { connectedAgents } from './connected-agents'
export { factoryFrame } from './factory-frame'
export { factoryPipeline } from './factory-pipeline'
export { factoryAgents } from './factory-agents'
export { factoryHarnesses } from './factory-harnesses'
export { labExperiments } from './lab-experiments'
export { labTabs } from './lab-tabs'
export { agentBuilder } from './agent-builder'
export { asAgent, asCommunity, withKnownRuns, withRunsAndUnknowns } from './rules'
export { meUnauth, meError, toastFail } from './shell'
