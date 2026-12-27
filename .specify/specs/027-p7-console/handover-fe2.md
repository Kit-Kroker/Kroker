# FE-2 handover: the v14 fidelity ladder (T1601..T2205)

## How to walk the demo (v14 §0.1)

Start the MSW console from the repository root:

```sh
cd interfaces/dashboard/frontend
VITE_API=msw npm run dev -- --host 127.0.0.1 --port 5176 --strictPort
```

Open <http://127.0.0.1:5176/?demo#/home> in a window at least 1680 px wide
(at 1440 the swarm board scrolls sideways and hides its Verified and Rejected
columns). Keep to the sidebar and the page's own buttons: reloading restarts
the demo.

| Step | Do | Look for |
| --- | --- | --- |
| 1 | Switch the composer pill from "Chain · graph" to "Swarm · goal", type a goal, press Enter. Type one acceptance criterion, press **Start swarm**. | New work item opens on Swarm with your goal; the swarm's view opens under that title. |
| 2 | Watch the board. | Tasks gain a claimant and a lease, the Claims tile rises. It takes about 15 s to reach step 3. |
| 3 | When the banner says Kroker rejected T4, press **Review the edit in Brain →**, then **Revert this edit**. | T4 in Rejected, the reason names builder-2's edit; Recent edits then reads "reverted v7". |
| 4 | **Inbox** → "Does the export contract include row order?" → **Not part of the contract**. | The question leaves the list; only the finalists decision remains. |
| 5 | **Work** → **Open swarm**. Wait a few seconds, then **Approve merge**. | All criteria verified, the merge gate banner; after approval "Merged · PR #212". |
| 6 | **Lab** → **Review in Inbox →** → **Approve both** → **Lab** again. | Both experiments read "scored" with a hidden score; the finalist banner is gone. |

`interfaces/ui/fidelity/demo.pw.ts` plays these steps with real clicks in
Chromium and Firefox. The demo's data is made up and lives in
`interfaces/dashboard/frontend/src/api/msw.demo.ts`.

## What this task changed in the product

- **Demo mode.** The generated mock examples are stateless, so the path could
  not be walked. `?demo` adds stateful handlers in the mock layer only.
- **The swarm view now re-reads an active swarm every 3 s** (run, decisions,
  board, activity). Before, claims and state changed only on reload. The
  contract serves no stream for them.
- **Evidence capture** takes `all`, knows 56 screens, and keeps the console
  shot when the prototype cannot be clicked to a screen.

## Screen matrix

`npm run evidence -w @kroker/ui -- all` writes to `.workspace/tmp/fidelity/`
(never commit it) at 1920×1080, dark and light. Verdicts below are by eye on
the dark pairs; the light theme was spot-checked only. **Match**: same layout
and components as v14, differences are data. **Gap**: something v14 draws is
absent or different, see the note.

| Screen | Verdict | Open gap |
| --- | --- | --- |
| Home | Match | With no single project selected the sentence reads "your projects’s graphs" (locked by a unit and a fidelity spec). |
| Chat, chat cards, run panel | Match | Card confirm label, row keys, warning, outcome (CR-FE-04); no agent arm on the run (right-panel CR). |
| Chat dock | Not compared | The script cannot open the dock on either side; `fidelity/chat-dock.pw.ts` covers it. |
| Inbox (list, decision, proposal) | Match | Decision facts have no keys, roles print as ids (CR-FE-03). |
| Work board | Match | Filters, paging and counters (work-list CR). |
| Work table | Match | No arm and no traversal columns' data on the wire. |
| New work, new swarm | Console only, by eye | No gates, dev limits or roster entries to show (new-work CR). |
| Run graph, inspector, rail | Match | No live session per node, no task lock read, no traversal counts (run CRs). |
| Run board | Gap | Columns are the contract's task statuses, not v14's live status set; divergence has no authoritative value (run-board CR). |
| Swarm | Match | Verified and Rejected columns need a wide window; no evidence reference or Kroker note on a task (swarm CRs). |
| Design (canvas, inspector, validation) | Gap | No node types, ports on edges or node settings in the contract (design CRs); the captured fixture is a 4-node graph. |
| Graphs, new graph | Gap | Graphs have no name, history has no change note (graph-names CR). |
| Artifacts | Gap | Producer, time and claim-check read "not recorded" (artifacts CR). |
| Brain (documents, recent edits, quarantine, recall) | Gap | Space usage, titles, quarantined document id, recall banks (brain CRs). |
| Factory pipeline | Match | Step purposes, usage window, last-change result (factory CRs). |
| Factory agents, harnesses, connected agents, agent builder | Console only, by eye | Prototype not reached; known gaps in the factory and builder CRs (no model-backed chat: FR-BLD-003 not met). |
| Lab experiments | Gap | No diff, gate results or "live" mark (CR-fe-lab-experiments). |
| Lab islands, case sets, rules, health | Match | Script shows the prototype on its Experiments tab for islands, rules and health; see CR-fe-lab-tabs. |
| Metrics | Gap | No working/waiting split, two chain-vs-swarm modes, several tiles "not measured" (metrics CR). |
| Automations | Gap | No rows for what already runs, no last run on the automation (automations CR). |
| Compare, Interfaces | Gap | Arms are graph+version, the per-stage heatmap is empty (compare CR). |
| Settings (members to where data lives, my agents) | Match | Contract gaps in the four settings CRs; People shows the fixture's two. |
| Settings organization, preferences | Reviewed by eye (D7) | No prototype screen reached. |

## Open gaps outside single screens

- **Edge** was not run: none is installed on this machine (`FIDELITY_EDGE=1`
  on a Windows runner is still owed). Safari is QA-3's manual pass.
- **Contrast** (the AA half of NFR-P7-12) was not checked; it needs QA-3's axe
  scan.
- **Evidence** captures 1920×1080 only; the ladder also names 1280×800. Widths
  down to 1024 are asserted by `fidelity/widths.pw.ts` instead.
- **Fidelity specs** mostly run dark only (fidelity-theme CR).
- The mock events route answers JSON, so the browser console shows one
  EventSource error on the MSW console.

## v14 §15 backend rows and the UI

Every row of the table has a surface in the console; no row is backend-only.
Parts of rows with **no** UI surface:

| §15 row | Missing in the UI |
| --- | --- |
| Memory | Edit and forget of a memory entry; reading by bank or kind. |
| Harnesses | The SDK harness (not served). The per-run proxy token is mentioned, not managed. |
| Models and keys | Rotate is shown disabled: the source carries no secret reference. |
| Custom steps (agent.custom) | No generic node type with typed outputs; the builder only adds an agent as a step. |
| Agent builder | No model-backed conversation. |

Rows marked Planned or New in v14 are drawn from mock data only and have no
backend yet: the screens prove the contract, not the behaviour.

## Open change requests

Filed: CR-FE-01 (shell data), CR-FE-02 (create chat), CR-FE-03 (decision
facts), CR-FE-04 (chat card). They are under
`.specify/specs/027-p7-console/change-requests/` on the `027-be2-platform` and
`027-be2-execution` branches, not on this one.

In this directory: `CR-fe-consistency.md` (owner's call on unadopted
components), `CR-fe-lab-experiments.md`, `CR-fe-lab-tabs.md`,
`CR-fe-rules-sweep.md`.

Drafted during the ladder, **not filed** (in the untracked
`.superpowers/sdd/tasks-fe/package/`): agent-builder, artifacts, automations,
brain-docs, brain-tabs, chat-card-data (filed as CR-FE-04), compare-interfaces,
connected-agents, design-node-config, design-node-types, factory-agents,
factory-frame, factory-harnesses, factory-pipeline, fidelity-theme,
graph-names, metrics, new-work-form-data, right-panel-data, run-board,
run-edge-traversals, run-session, settings, settings-access, settings-company,
settings-you, swarm-board, swarm-left, work-list-filters. Each is named
`CR-fe-<name>.md`. Filing them is the orchestrator's call.
