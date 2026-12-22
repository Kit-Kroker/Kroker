---

description: "Phase-3 UI track tasks for 027-p7-console, rescoped: v14 visual fidelity is the hard requirement"
---

# Tasks: P7 phase 3 — UI track (FE), v14 visual fidelity

**Input**: [spec.md](spec.md) and its domain files (frozen), [plan.md](plan.md), [gate2-signoff.md](gate2-signoff.md),
[traceability.md](traceability.md), the frozen `api-v1.0.0` contract through the generated clients, the v14 references
below, and the logic layer on branch `027-fe1-foundation`.

**Goal**: every v14 screen looks and is laid out as v14 says. Branch `027-fe1-foundation` proves logic (clients, MSW,
stores, behaviour, 1016+ unit tests) and not appearance. A task is **not done** on green unit tests.

**Why the existing UI fails (audit, 2026-12-15, HEAD `87747164`)**

1. About 634 `var()` uses in dashboard views name tokens that do not exist (`--sp-*`, `--rad-*`, `--fs-*`, `--bg-*`,
   `--border-subtle`, `--accent-primary`, …). The browser drops those declarations: no padding, radius, border or size.
   jsdom does not resolve CSS, so every unit test still passes.
2. Views were built as generic panels, not from the v14 layout (for example Home has two auto-fit cards and no 48 px
   greeting, starter chips or v14 composer). Most views use few or no `@kroker/ui` components.
3. No test asserts layout; the four `p7.*.pw.ts` files assert that test ids are visible.

## References and precedence

| Ref | Path (from the primary checkout `/home/maksim/work/Kroker`) | Authoritative for |
|---|---|---|
| **S** | `docs/reference/kroker-ui-spec-v14.md` (cited `v14 §x`) | structure, order, labels, states, behaviour, every value it states |
| **P** | `docs/reference/Pipeline management prototype-project (2)/Pipeline Canvas v14.dc.html` (cited `P:from–to`) | CSS values S does not state: sizes, grids, spacing, radii, type, colour roles |
| **T** | `docs/reference/Pipeline management prototype-project (2)/tokens/tokens.css` | palette and scales |

S has almost no CSS values, so **S alone cannot produce fidelity**: each screen task reads its **P** range first.
S and P are **gitignored** and absent from the FE worktree. Read them by absolute path. Never copy P, T or screenshots of
P into a commit (the repository is public). Committed tests carry only the extracted numbers, each with its `P:line`.

**Conflicts** (S wins). **User gate passed 2026-12-16**: the owner confirmed rulings D1–D8 as written below, and
chose to keep the 35 uncommitted worktree files as the design direction (T1001 takes its **Kept** branch).

| # | Conflict | Ruling |
|---|---|---|
| D1 | Sidebar width: S §1 says 260 px, P:32 has 256 px | 260 px |
| D2 | S §7 lists four Factory tabs, then three | four (S §0.1 "Changed") |
| D3 | P is a fixed 1920×1080 canvas; NFR-P7-13 wants 1280 px up, usable at 1024 px | P's values at 1920; side panels keep their width, centre columns flex; below 1280 see T2203 |
| D4 | P uses literals outside the token scale (type 9–48 px; radii 2–16 px) | a literal used twice or more becomes a token (T1102); views use tokens only |
| D5 | P uses a few hex/rgba literals (`#2a3140`, `rgba(160,140,255,.14)`) | nearest token (`--line-strong`, `--status-waiting-tint`) |
| D6 | S §12–§13 and the frozen spec differ in names (Company vs Instance, Organization page) | frozen spec and capabilities decide what renders (FR-X-014); v14 decides how it looks |
| D7 | Sign-in, loading, error and Organization have no v14 drawing | built from the same tokens and the Settings page pattern; reviewed by eye |
| D8 | The branch's run view has a third tab, Recall; S §5 has Graph · Board only, and S §6.2 puts Recall in Brain | two tabs as S; per-run recall rows live in Brain → Recall (T2004), which reuses `RecallPanel.vue` |

**Grid notation.** A grid written `1.5fr` in a task means `minmax(0,1.5fr)`, as P writes it.

**Data gaps.** The contract is frozen. If a v14 element needs data the contract does not carry, render the absent state
(FR-X-018, never a made-up value), record it in the task report, and add it to
`.specify/specs/027-p7-console/change-requests/` as a new CR. Do not change `api/**` or generated code.

## Who executes, where, and branches

- **UI crew** (orchestrator plus the seats it assigns) in the dedicated worktree `/home/maksim/work/Kroker-027-fe1`.
  Authors do **not** commit; the orchestrator integrates and commits. BE and QA work is never read or edited here.
- **Branch**: after T1001, cut `027-fe2-v14-fidelity` from `027-fe1-foundation`. Its nine commits stay as the base.
- **PR**: #33 is **closed, not merged** (checked 2026-12-15). Recommendation: do not reopen it; open one new PR from
  `027-fe2-v14-fidelity` to `main` that says it **supersedes #33** (same nine commits plus the fidelity work).
- **One owner per shared file** in a stage: `tokens.css`, `router.ts`, `P7Shell.vue`, `ui/src/index.ts`,
  `showcase/registry.ts`, `fidelity/fixtures/index.ts`. Parallel tasks hand their lines to that owner.
- Every authored file stays under 1000 lines (`python scripts/check_file_size.py --full`). Several views are near it
  (`P7RunView.vue` 980, `ChatView.vue` 910, `SwarmRunView.vue` 856): rebuild them as smaller components.

## Keep / rebuild audit of `027-fe1-foundation`

Paths are under `interfaces/`. "Template+CSS" means: keep `<script>` logic, stores and test ids; rewrite markup and style.

| Asset | Verdict | Note |
|---|---|---|
| `dashboard/frontend/src/api/{clients,msw.node}.ts`, `api/generated/**` | **Keep** | unchanged |
| `dashboard/frontend/src/api/msw.browser.ts` | **Extend** | scenario overrides for tests (T1110) |
| `app/*.store.ts`, `shared/{classB,format,openEnum,shortcuts}.ts`, `features/brain/diffUtils.ts`, `app/p7Commands.ts`, `app/router.ts` | **Keep** | extend only where a task says (palette list, status mapping) |
| `*.test.ts` (behaviour) | **Keep** | update selectors only; a removed assertion needs a reason in the report |
| `app/P7Shell.vue` | **Rework** | wiring kept; `needsYou: false` and the two-value chat status are placeholders (T1401) |
| `app/theme.css` | **Rework** | drop `--ground-1`/`--link` aliases; base styles from P:19–27 |
| `ui/src/tokens/tokens.css` | **Extend** | colour values already equal T; repo adds 4 canvas tokens; type and radius scales short (T1102) |
| `ui/src/components/console_sidebar` (757 lines) | **Rework** | T1402 |
| `ui/src/components/{command_palette,decision_card,kanban,graph_canvas,node_palette}` | **Rework** | restyle to P; wire into the dashboard views that now redraw them (run view draws its own nodes) |
| `ui/src/components/{principal_avatar,trust_zone_frame,mode_chip,quota_bar,diff_view}` | **Keep, restyle** | P values (T1301) |
| `ui/src/components/{button,field,filter_chip,tag,status_pip,status_tag,segmented_control,tab_bar,list_row,surface,detail_pane,stat,heatmap,rail,timeline,toasts,issue_list,check_row,check_matrix,step_list,toggle_menu}` | **Reuse if it matches P, else restyle** | decided in T1301–T1303 |
| `ui/src/components/{app_header,footer_bar,catalog_card,start_run_modal}` | **Leave** | v5 pieces; reused only where a task names them; deletion is out of scope |
| `features/**/*.vue`, `shared/{P7DecisionCard,RecallPanel}.vue` | **Template+CSS rebuild** | every one, by the screen tasks |
| `ui/p7.*.pw.ts` (4 files) | **Keep** as smoke | fidelity specs are new, beside them |

## Verification contract (part of every task)

A UI task is done only when **all** pass; the report quotes the output.

1. `python scripts/check_ui.py` (typecheck, raw colours, token baseline, builds, vitest, Playwright, and from T1109 on
   the whole fidelity suite in Chromium and Firefox; the `ui` CI job runs the same script, so CI gates both engines).
2. Its own fidelity spec while working: `npm run test:fidelity -w @kroker/ui -- <name>` (both engines).
3. Evidence: `npm run evidence -w @kroker/ui -- <name>` writes P-beside-app PNGs (dark and light, 1920×1080 and
   1280×800) to `.workspace/tmp/fidelity/<name>/`. The reviewer opens them and answers *match* or lists differences.
   A difference is fixed, or recorded as a D-ruling or data gap. "Looks close" is not a verdict.

A fidelity spec asserts, per the task's bullets: **structure** (elements present), **order** (document and visual),
**geometry** (bounding boxes within ±1 px of the cited value), **style** (computed type size, weight, radius; colours
compared with the resolved token, never a hex literal) and **states** (empty, loading, error, selected, hover or
focus where v14 shows one). A task writes its spec first and sees it fail.

## Format: `[ID] [P?] [Story] Description`

`[P]` = can run beside the other open tasks of its stage. Stories: `[US1]` daily loop, `[US2]` factory and Lab,
`[US3]` automations and reach, `[US4]` gateway and swarm, `[US5]` hybrid. Setup, foundation and polish carry none.
Task ids `T1001`–`T2205` do not collide with the BE ids (`T101`–`T906`).
`fe/` = `interfaces/dashboard/frontend/src/` · `ui/` = `interfaces/ui/` · `V:<name>` = verification items 1–3 for
spec `ui/fidelity/<name>.pw.ts`.

```text
S0 setup → S1 tokens → S2 harness → S3 primitives → S4 shell → S5 Home/chat → S6 Inbox → S7 Work
  → S8 Run/graph → S9 secondary → S10 agent layer → S11 factory/reach → S12 consistency
```

---

## S0 — Setup

- [ ] T1001 Settle the uncommitted pass in the worktree: 35 modified files under `interfaces/dashboard/frontend/src/`
  (bulk-written 2026-12-15 22:48; renames undefined tokens, adds a "CSS token integrity" test to
  `fe/app/boundaries.test.ts`). The owner chose **Kept** at the user gate (2026-12-16). **Kept**: review the diff, fix the name it leaves
  (`--status-ok` in `ui/src/components/check_matrix/CheckMatrix.vue`; `--cols` resolves through Heatmap's bound style), run check 1, hand to the orchestrator to commit. **Not kept**: the orchestrator restores the
  35 files after the owner confirms (the edit is lost; it exists nowhere else). Either way the remaining undefined uses
  enter T1101's baseline, so neither outcome blocks check 1. Then cut `027-fe2-v14-fidelity`.
  Verify: `git -C /home/maksim/work/Kroker-027-fe1 status --short` empty; `python scripts/check_ui.py`.

## S1 — Design tokens (v14 §0, §1; foundation for every screen)

- [ ] T1101 Token integrity gate: `scripts/check_css_tokens.py` + `tests/test_check_css_tokens.py`, wired as a step of
  `scripts/check_ui.py` beside `raw-colours`. It fails on any `var(--x)` in `.vue`/`.css` under `ui/src` and `fe/`
  that resolves to no declaration (tokens, theme, same file or a bound inline style) and names no fallback. Ratchet:
  `scripts/css_tokens_baseline.txt` lists today's undefined uses (`path: --name`, one per line, generated once by
  `--write-baseline`); the gate fails on a use not in it and on a baseline line that no longer occurs, so each screen
  task deletes its own lines and the file only shrinks; T2202 requires it empty. Replaces the vitest check from T1001
  if that was kept. Verify: the new pytest (new use fails, stale baseline line fails, baselined use passes);
  `python scripts/check_css_tokens.py` exits 0.
- [ ] T1102 Audit and extend `ui/src/tokens/{tokens.css,tokens.md,tokens.pw.ts}` against T and P: colours, shadow,
  backdrop stay (equal to T today; assert all of them in both themes). Literals equal to an existing step map to it (type 11/12/13/15/17 → `--text-xs…xl`; radius 4/8/12 →
  `--radius-sm…lg`). Add a step for every other literal P uses twice or more: type 9, 9.5, 10, 10.5, 11.5, 12.5, 13.5,
  14, 16, 18, 19, 20, 22, 24, 30, 48 px; radius 2, 3, 5, 6, 7, 9, 10, 14, 16 px and round (50%); weights 400/500/600/700;
  layout widths used by three or more screens. Record the full table "P literal (count) → token" in `tokens.md`, made
  by a script over P so no literal is missed; a value used once stays a literal in its component.
  Declare in both themes where it is a colour or shadow (TOKENS-3). Verify: `npm run test:pw -w @kroker/ui -- tokens`
  (the existing `ui/src/tokens/tokens.pw.ts`, extended to assert every token resolves in both themes; the fidelity
  harness comes later in T1109), `python scripts/check_css_tokens.py`.
- [ ] T1103 [P] Fonts and base: self-host IBM Plex Sans and Mono 400/500/600 (`@fontsource`, exact pins) in place of the
  Google Fonts link in `interfaces/dashboard/frontend/index.html` and the showcase, so screenshots are deterministic and
  air-gapped installs match; `fe/app/theme.css` base from P:19–27 (scrollbar 10 px P:19, keyframes P:23–24, link colours P:25–26,
  `font-family: inherit` on controls P:27, visible focus ring for NFR-P7-12). Verify: `python scripts/check_ui.py`; a new
  `ui/showcase/fonts.pw.ts` asserts both fonts report loaded and no request leaves localhost.

## S2 — Visual-test harness (before any screen task)

- [ ] T1109 Harness in `ui/fidelity/`: `harness.ts` (open a route with a fixed viewport, theme, frozen clock, reduced
  motion, fonts ready; helpers `box`, `expectOrder`, `expectColumns`, `expectToken(el, prop, '--x')`, `expectType`),
  `playwright.config.ts` projects `chromium` and `firefox` (optional `msedge` via `FIDELITY_EDGE=1`), scripts
  `test:fidelity` and `evidence` in `ui/package.json`. The root `ui/playwright.config.ts` gets `testIgnore: 'fidelity/**'`
  so `test:pw` keeps its scope. `scripts/check_ui.py` gains a Firefox install and a `fidelity` step (after
  `playwright`) running `test:fidelity` in both engines, with cases in `tests/test_check_ui.py`. If
  `.github/workflows/ci.yml` still has no `schedule:` trigger, add a daily one (constitution, "CI checks every track
  … daily"); the QA track raised the same gap, so whoever lands first adds it and the other only checks it exists. Amend `ui/AGENTS.md` "No hex values in Playwright assertions": `fidelity/` may assert pixel
  geometry cited to S or P; hex stays forbidden. Verify: `npm run test:fidelity -w @kroker/ui -- harness` (a spec that
  must fail on a wrong width, a wrong order and a wrong token); `pytest tests/test_check_ui.py tests/test_verify.py`; `npm run test:pw -w @kroker/ui` collects
  no `fidelity/` file.
- [ ] T1110 Deterministic states: `ui/fidelity/fixtures/{index.ts,<screen>.ts}` and a hook in `fe/api/msw.browser.ts`,
  compiled only when `VITE_API=msw`, that applies per-test overrides (named `x-kroker-example` cases, or bodies typed
  against the generated `paths`) before boot: `ok`, `empty`, `error`, `busy` (rich data matching what P shows, so
  side-by-side evidence compares like with like). Verify: `V:fixtures` (same route renders each state);
  `npm run typecheck -w sdlc-dashboard`; production build contains no hook (grep in the spec).
- [ ] T1111 Evidence capture `ui/fidelity/evidence.ts`: opens P from `KROKER_V14_PROTOTYPE` (default: the absolute path
  in the table), navigates to each screen by its buttons and `data-screen-label`, shoots P and the app at the same
  viewport and theme, writes `<name>-{p,app,side}.png` under `.workspace/tmp/fidelity/`. P loads React from unpkg, so
  this is a local, developer-run step, never CI; it exits non-zero if P cannot load. Also a regression lock:
  `toHaveScreenshot` baselines of the **app** (Chromium, Linux only) added by each screen task **after** the reviewer
  says match. Verify: `npm run evidence -w @kroker/ui -- home` produces the three files.

## S3 — Shared primitives (v14 §0; each: component + `.md` clauses + profiles + `.spec.ts` + `.pw.ts`)

- [ ] T1301 [P] Identity and zone marks in `ui/src/components/{principal_avatar,mode_chip,trust_zone_frame,quota_bar,diff_view,status_pip}`:
  person round with initials, Kroker square filled, agent square dashed + mono id + "agent" chip + "on behalf of";
  Chain neutral / Swarm running colour; dashed "Agent zone · agents may write" vs solid "System zone · only Kroker
  writes"; dots purple/blue/hollow/green/red (v14 §0, §1.1; P:76, 1413, 1680). Verify: `V:primitives-marks`.
- [ ] T1302 [P] Controls in `ui/src/components/{button,filter_chip,segmented_control,tab_bar,field,toggle_menu,tag}`:
  P's primary (inverse ink), secondary (line-strong), ghost, pill, round send (34 px), segmented tabs (3 px inset,
  radius 9/6, P:2027–2028), inputs, switch. Verify: `V:primitives-controls`.
- [ ] T1303 [P] Containers in `ui/src/components/{surface,detail_pane,list_row,stat,rail}` plus `modal` and `page_header`
  (new): card radius 10/14, panel on `--ground-shell`, facts grid 130px/1fr (P:2061), modal shell (radius 14, overlay
  shadow, backdrop, Esc, focus trap), page header (24 px/600 title, 13.5 px subtitle, P:2025–2026). Export from
  `ui/src/index.ts`, register in `showcase/registry.ts`. Verify: `V:primitives-containers`.

## S4 — Global shell (v14 §1, §0 platforms)

- [ ] T1401 [US1] Shell data in `fe/app/{P7Shell.vue,shell.store.ts}`: chat rows carry real waiting-on-me ("you"),
  the five statuses of FR-SH-004, Pinned/Today/Earlier with needs-me first, source·status·age tooltip, mode per run;
  counters (inbox "For me", in flight, agents online). Derive only from contract fields; gaps to a CR.
  Verify: `npm run test -w sdlc-dashboard -- shell P7Shell`.
- [ ] T1402 [US1] Sidebar, v14 §1.1; P:32–97. Order top to bottom: project switcher (26 px mark, "Kroker · ‹company›",
  menu with dot, name, description, check, Project settings, + New project, All projects), New chat, Inbox+badge,
  Work+badge, Artifacts, Brain, Factory, Lab (indented), Automations, Metrics, "● n agents online", Search chats
  ("No chat matches."), Pinned/Today/Earlier, project squares + ∗ + "+", gear, theme. 260 px (D1), padding 12/10/10,
  14 px nav rows, radius 8. Factory stays active on graphs, compare, interfaces, detailed editor.
  Files: `ui/src/components/console_sidebar/*`, `fe/app/P7Shell.vue`. Verify: `V:shell-sidebar`.
- [ ] T1403 [US1] Shell frame and toasts, v14 §1, §1.3; P:28–31, 2624–2627. Sidebar + main, full height, main scrolls;
  toast bottom centre (bottom 52 px, max 900 px, radius 9, above overlays), success 2.8 s, errors 5.2 s red; every
  write's toast says what changed and for whom. Sign-in, loading and error screens per D7. Files: `fe/app/{P7Shell.vue,
  SignInView.vue,shell/Toasts.vue,ui.store.ts}`, `ui/src/components/toasts`. Verify: `V:shell-toasts`.
- [ ] T1404 [US1] Command palette, v14 §1.2; P:2247–2260. Overlay, search, every listed command the caller may use
  (including "Open swarm ‹id›"), arrows, Enter, Esc; Mod+K and Mod+J shown as "Ctrl+" or "⌘". Files:
  `ui/src/components/command_palette/*`, `fe/app/p7Commands.ts` and test. Verify: `V:shell-palette`.

## S5 — Home and chat (v14 §2)

- [ ] T1501 [US1] Home, v14 §2.1; P:704–750. Centred column, two radial tints, 120 px top space, 48 px/600 two-line
  greeting with the caller's first name, promise line (15 px, max 720), 56 px gap, two cards side by side (1100 px,
  gap 16, radius 14): "Waiting on you" (≤5, "Inbox →") and "In progress" (≤5, "All work →") with mode chip, dot, title,
  source and stage, elapsed, Open; swarm rows "criteria m/n · agents · claims used/max"; both empty texts.
  Files: `fe/features/home/*`. Verify: `V:home`.
- [ ] T1502 [US1] Home composer, v14 §2.1; P:728–749. Pinned to the bottom, 920 px: starter chips, waiting-bordered box
  (radius 16, overlay shadow), textarea, attach button, run pill "Chain · graph"/"Swarm · goal", graph, mode and budget
  pills (hidden in Swarm), round send, hint. Enter sends; Swarm Enter opens New work item with the goal. Files:
  `fe/features/home/{HomeComposer.vue (new),HomeView.vue}`. Verify: `V:home-composer`.
- [ ] T1503 [US1] Chat thread, v14 §2.2; P:751–818. Header (title, visibility chip, Pin, avatars), thread column max
  840 px, message kinds person, Kroker, agent, system event; 30 px avatars (radius 9); composer with placeholder and
  "Kroker proposes, you confirm." Files: split `fe/features/chat/ChatView.vue` into `ChatHeader.vue`,
  `ChatMessage.vue`, `ChatComposer.vue`. Verify: `V:chat-thread`.
- [ ] T1504 [US1] Kroker cards and decision cards in the thread, v14 §2.2; P:777–805. Card max 560 px, radius 10, rows,
  Confirm/Cancel, warning line, status after answer; all six card kinds; decision card mirrors Inbox and shows who
  decided. Files: `fe/features/chat/ChatCard.vue`. Verify: `V:chat-cards`.
- [ ] T1505 [P] [US1] Right panel, v14 §2.2; P:819–861. 340 px on `--ground-shell`, padding 22/20: Run block (2-up tiles,
  52px/1fr facts, Open graph), Pull to local states and Push back/Release, "No run yet…" text, People with "+ Add",
  Who can see this chat. Files: `fe/features/chat/ChatRightPanel.vue`. Verify: `V:chat-panel`.
- [ ] T1506 [P] [US1] Chat dock (Mod+J), v14 §2.2; P:2525–2585. 460 px right panel, top 52, bottom 30, same thread and
  composer, "Open full", close. Files: `fe/features/chat/ChatDock.vue`. Verify: `V:chat-dock`.

## S6 — Inbox (v14 §3)

- [ ] T1601 [US1] Inbox list pane, v14 §3; P:2022–2052. 460 px, padding 28/24/40, title and exact subtitle, segmented
  For me / My projects with counts, cards (kind label tinted, age, title, "project · work item", "waiting on ‹names›"),
  empty "Nothing waiting on you.", Proposals group below with state labels. Files: `fe/features/inbox/*`.
  Verify: `V:inbox-list`.
- [ ] T1602 [US1] Decision detail for all nine kinds, v14 §3 (both tables); P:2053–2107. Max 720 px, gap 18: lead, facts
  grid 130px/1fr at 13.5 px, inline text and toggle where the kind needs it, outcome line per button, "Open the chat →",
  "Also sent to ‹names›", Technical details ▾; answered state; unknown kind per FR-X-016. Files:
  `fe/shared/P7DecisionCard.vue`, `ui/src/components/decision_card/*`. Verify: `V:inbox-card`.
- [ ] T1603 [US2] Proposal detail, v14 §3 "Proposals". Now / Proposed / Why, before → after per metric, verdict,
  Measure on benchmark → Apply as new version · Dismiss. Files: `fe/features/inbox/ProposalDetail.vue` (new).
  Verify: `V:inbox-proposal`.

## S7 — Work and New work item (v14 §4)

- [ ] T1701 [US1] Work board, v14 §4.1; P:1755–1810. Padding 28/36/40, header text, Mode filter, status filters with
  counts, Board/Table toggle; six equal columns (gap 12): Swarms, Triage, Planning, Building, Reviewing, Closed, header
  with count, "◉ n need you" and stage line; card (radius 10, padding 12/13): mode chip first, source ref, id, title,
  outcome dot, where, footer owner·cost·elapsed·Open; swarm card per S; waiting cards outlined purple; "unpriced".
  Files: `fe/features/work/*`, `ui/src/components/kanban/*`. Verify: `V:work-board`.
- [ ] T1702 [US1] Work table, v14 §4.1; P:1811–1836. Grid `86px 1.5fr 140px 1.1fr 140px 1.3fr 132px 84px 80px 104px`
  (max 1840), columns in S's order, mode under the id. Files: `fe/features/work/WorkTable.vue` (new).
  Verify: `V:work-table`.
- [ ] T1703 [US1] New work item modal, chain, v14 §4.2; P:2421–2493. 760 px, radius 14, title and close, goal textarea
  (min 110 px, "Describe the work to queue it."), five "How to run it" choices, spending limit with note, four gate
  tiles, dev note, footer "You will see it in Work right away.", Queue run. Files: `fe/features/work/NewWorkModal.vue`,
  `ChainOptions.vue` (new). Verify: `V:new-work`.
- [ ] T1704 [US4] New work item, swarm form, v14 §4.2; same range: numbered criteria with × and "+ Add a criterion",
  roster, bounds (budget, claims, wall-clock), who may join; limit, gates and note hidden; "Start swarm" opens the swarm.
  Files: `fe/features/work/SwarmOptions.vue` (new). Verify: `V:new-swarm`.

## S8 — Run view, Board and Detailed editor (v14 §5.1–§5.3)

- [ ] T1801 [US1] Run frame and rail, v14 §5.1; P:98–230. Header (back, run id, title, state, graph, "pinned · sha",
  "read-only in Observe"), tabs Graph · Board (the Recall tab is removed, D8), Observe · Design switch, Chat button, 264 px rail: state,
  progress, spend and elapsed tiles, waiting decision, outcome legend. Files: split `fe/features/run/P7RunView.vue` into
  `RunHeader.vue`, `RunRail.vue`. Verify: `V:run-rail`.
- [ ] T1802 [US1] Canvas, v14 §5.1; P:273–419. Nodes 172 px on `--ground-raised`, gate pills 170×52 radius 26, typed
  ports and edges, five node states, animated active edge, "revise · max 2 · then escalated", four sinks, dot grid,
  hover tooltip 270 px (From, To, State), zoom and fit, 420 px pending-decision popover. Use `GraphCanvas`, not
  hand-drawn divs. Files: `ui/src/components/graph_canvas/*` (≤1000 lines each), `fe/features/run/RunCanvas.vue` (new).
  Verify: `V:run-canvas`.
- [ ] T1803 [US1] Inspector and live session, v14 §5.1; P:420–518. Kind, type, purpose, status, activations, "Model on
  this node · configured / answered" + defect note, claim-check refs, ports, "Inside code · read-only" + "Board →",
  session stream, Pull to local, steer box with both helper texts, inline tool escalation with Approve/Deny.
  Files: `fe/features/run/{RunInspector.vue (new),P7RunLiveSession.vue}`. Verify: `V:run-inspector`.
- [ ] T1804 [P] [US1] Board tab, v14 §5.2; P:674–703. Padding 28/36, status columns, card id, tag, title, status, meta,
  divergence marker (FR-RUN-004). Files: `fe/features/run/P7RunBoardTab.vue`. Verify: `V:run-board`.
- [ ] T1805 [US2] Design mode: palette and canvas editing, v14 §5.3; P:231–272, 282–330, 596–673. "← Simple view ·
  Factory · Pipeline · Detailed", Add a node palette (search, stage groups, legend, "Planned · not shipped"), drag,
  connect only on matching payloads, edge editor, Del, Mod+Z, Valid / n errors, Save version, Run, draft indicator.
  Files: `fe/features/graphs/{DesignView.vue,DesignToolbar.vue (new)}`, `ui/src/components/node_palette/*`.
  Verify: `V:design-canvas`.
- [ ] T1806 [US2] Design inspector and validation panel, v14 §5.3; P:519–595: node config controls (segments, stepper,
  toggle, radio), ports, Delete node, the eight checks by name. Files: `fe/features/graphs/{DesignInspector.vue,
  ValidationPanel.vue}` (new). Verify: `V:design-inspector`.

## S9 — Secondary screens (v14 §5.4, §6.1, §11, §12, §13, §16)

- [ ] T1901 [P] [US2] Graphs, v14 §5.4; P:2108–2176: catalog cards (3-up, gap 14), New graph modal (620 px, P:2494–2524),
  Definition history grid with ● live / Make live, PipelineConfig checks, 460 px side panel. Files:
  `fe/features/graphs/GraphsView.vue`, `NewGraphModal.vue` (new). Verify: `V:graphs`.
- [ ] T1902 [P] [US2] Compare and Interfaces, v14 §5.4; P:2177–2246: 1400 px arm table, rework heatmap
  `330px repeat(18,1fr)` gap 3, containment matrix. Files: `fe/features/{compare,interfaces}/*`,
  `ui/src/components/{heatmap,check_matrix}`. Verify: `V:compare`.
- [ ] T1903 [P] [US1] Artifacts, v14 §6.1; P:1343–1373: kind chips, rows `28px 1fr 130px 90px`, 560 px detail with rows,
  Open the chat / Show on the graph / Download, claim-check footer. Files: `fe/features/artifacts/*`.
  Verify: `V:artifacts`.
- [ ] T1904 [P] [US3] Automations, v14 §11; P:1977–2021: max 1180, four template cards, "Yours" grid
  `52px 1.4fr 1fr 130px 140px 80px` with switch and Run now, "From Kroker" three cards. Files:
  `fe/features/automations/*`. Verify: `V:automations`.
- [ ] T1905 [P] [US1] Metrics, v14 §12; P:1837–1976: 7d/30d/90d, Chain vs swarm and Lab health (2-up, 1100 px), Quality
  cards, proposal banner, four KPI tiles with sparkline and delta, stacked weekly bars, "Where run time goes", Return
  on spend steppers, By source; empty states instead of synthetic numbers. Load the `dataviz` skill first.
  Files: `fe/features/metrics/*`. Verify: `V:metrics`.
- [ ] T1906 [US1] Settings frame and project pages, v14 §13, §13.1; P:862–965: 236 px nav in three groups, 24 px title,
  Members and roles (`34px 1fr 180px 200px 90px`), Who decides (all rows incl. the four v14 kinds), Connected
  resources (2-up by group). Files: split `fe/features/settings/SettingsView.vue`, `SettingsConnectedResources.vue`.
  Verify: `V:settings-project`.
- [ ] T1907 [P] [US4] Quotas and both matrices, v14 §13.1; P:919–965: agent role × tool and role × Brain space
  (`150px repeat(6,1fr)`, Lab rules locked "read 🔒"), quota rows with "Used today". Files:
  `fe/features/settings/{SettingsToolAccess,SettingsBrainSpaces,SettingsQuotas}.vue`. Verify: `V:settings-access`.
- [ ] T1908 [P] [US3] Company/Instance pages, v14 §13.2, §16.4; P:966–1098, 2598–2623: People, Integrations (cards, status,
  connect review 580 px), Models and keys (banner, sources, routing with one-click ADR-6 fix, budgets; add-provider
  640 px), Where data lives (two plane cards and table); Community title "Instance settings". Files:
  `fe/features/settings/{SettingsPeople,SettingsIntegrations,SettingsModelsKeys,SettingsBudgets,SettingsWhereDataLives}.vue`,
  `ConnectModal.vue`, `AddProviderModal.vue` (new). Verify: `V:settings-company`.
- [ ] T1909 [P] [US3] You: My agents (MCP) and Organization, v14 §13.3, §16.4; P:1072–1098, 2586–2597: client tabs, command,
  capabilities, connections with Revoke; Organization page per D7; Enterprise controls absent, not greyed.
  Files: `fe/features/settings/{SettingsMyAgents.vue,SettingsOrganization.vue (new)}`. Verify: `V:settings-you`.

## S10 — Agent layer (v14 §5.5, §6.2, §8.5)

- [ ] T2001 [US4] Swarm header and left column, v14 §5.5; P:1374–1425. Mode chip · id · Observe, 22 px goal, all states,
  three 150 px bound tiles with bars (waiting colour above 85%), 330 px column: criteria with the dashed "Agent says"
  and solid verified cells and footnote; roster rows with agent avatar, locked role, family, revoked dimmed.
  Files: split `fe/features/run/SwarmRunView.vue` into `swarm/{SwarmHeader,Criteria,Roster}.vue`.
  Verify: `V:swarm-left`.
- [ ] T2002 [US4] Swarm centre and right, v14 §5.5; P:1426–1495. Rejection banner and "Review the edit in Brain →", merge
  banner with Approve merge only when all verified, five-column task board (lease, evidence, Kroker note), recorded
  snapshot note; 380 px column: inline decision, activity with glyphs, steer chips and input.
  Files: `fe/features/run/swarm/{Banners,TaskBoard,Activity,Steer}.vue`. Verify: `V:swarm-board`.
- [ ] T2003 [US4] Brain frame and Documents, v14 §6.2; P:1625–1703. Zone chips in header, tabs Documents · Recent edits ·
  Quarantine (badge) · Recall, author filter, 270 px spaces (lock, count, storage bar, 80% warning), 280 px space panel
  and document list, document view with flagged lines, version history with diff, Revert this edit / everything by
  session. Files: `fe/features/brain/{BrainView.vue,BrainDocumentsTab.vue}`, `SpaceList.vue`, `VersionHistory.vue` (new).
  Verify: `V:brain-docs`.
- [ ] T2004 [US4] Recent edits, Quarantine, Recall (rows per run or swarm, D8), v14 §6.2; P:1704–1754: grids
  `24px 150px 70px 1fr 90px 130px 190px` and `90px 140px 1fr 80px`, max widths 1100/980, "Ask the Owner to revert",
  Keep quarantined · Release as quoted text. Files: `fe/features/brain/{BrainRecentTab.vue (new),
  BrainQuarantineTab.vue}`, `fe/shared/RecallPanel.vue`. Verify: `V:brain-tabs`.
- [ ] T2005 [P] [US4] Connected agents, v14 §8.5; P:1113–1153: explainer, "Connect your agent" panel (all fields, command,
  tool list, "Never available to agents…"), session grid `24px 170px 150px 130px 1fr 200px 90px`, quota bars, Revoke.
  Files: `fe/features/agents/*`. Verify: `V:connected-agents`.

## S11 — Factory and reach (v14 §7–§10, §17)

- [ ] T2101 [US2] Factory frame, top bar and change strip, v14 §7, §7.1, §7.2; P:1099–1112, 1228–1261: title, subtitle,
  scope switch, four tabs (D2), pipeline picker with usage line or nothing, Simple · Detailed, + New pipeline,
  last-change or draft strip with Discard · Measure · Publish. Files: `fe/features/factory/{FactoryView.vue,
  ChangeStrip.vue (new)}`, `fe/app/FactoryPage.vue`. Verify: `V:factory-frame`.
- [ ] T2102 [US2] Phases, steps and step panel, v14 §7.3–§7.5; P:1262–1321: legend, four columns with arrows, step cards,
  gate badges, dashed shadow, "+ Add a step", 400 px panel (S) with warning+Fix, agent rows and model pills, facts
  grid, gate policy, actions; refused removals show the reason. Files: split
  `fe/features/factory/FactoryPipelineTab.vue` into `PhaseColumns.vue`, `StepPanel.vue`. Verify: `V:factory-pipeline`.
- [ ] T2103 [US2] Agents, v14 §8.1–§8.4; P:1154–1227, 2361–2420: 260 px list (groups, dots), agent page rows
  `200px 1fr 120px` with source and reset, all section groups, draft bar, 380 px "What will run" (checks and effective
  YAML), New agent dialog (860 px). Files: `fe/features/factory/FactoryAgentsTab.vue`, `AgentFields.vue`, `WhatWillRun.vue` (new).
  Verify: `V:factory-agents`.
- [ ] T2104 [P] [US2] Harnesses, v14 §9; P:1322–1342: table with ✓ ~ ✕ columns, Company rules box, footer, + Add harness.
  Files: `fe/features/factory/FactoryHarnessesTab.vue`. Verify: `V:factory-harnesses`.
- [ ] T2105 [US2] Agent builder overlay, v14 §10; P:2261–2360: full screen, Back, title, shadow note, chat left, draft
  right with Configure and Test, all §10.4 fields, three modes and their button labels. Files:
  `fe/features/factory/AgentBuilderModal.vue`, `BuilderChat.vue`, `BuilderConfigure.vue`, `BuilderTest.vue` (new).
  Verify: `V:agent-builder`.
- [ ] T2106 [US2] Lab frame and Experiments, v14 §17, §17.1; P:1496–1562: header, View as, finalist banner, lifecycle
  filter, registry grid (11 columns, P:1519), 430 px detail (hypothesis, diff, gates, metrics with system-zone label,
  flags, lineage, lifecycle); agent view shows "hidden" and no write control. Files:
  `fe/features/lab/{LabView.vue,LabExperimentsTab.vue}`, `ExperimentDetail.vue` (new). Verify: `V:lab-experiments`.
- [ ] T2107 [US2] Lab other tabs, v14 §17.2–§17.6; P:1563–1624: islands 5 columns, case sets 3-up, eight rules (900 px),
  health six tiles with 8-day bars. Files: `fe/features/lab/{LabIslandsTab,LabCaseSetsTab,LabRulesTab,LabHealthTab}.vue`.
  Verify: `V:lab-tabs`.

## S12 — Cross-screen consistency (v14 §0, §14, §15, §16)

- [ ] T2201 Rules sweep `ui/fidelity/rules.pw.ts` over every route: mode chip wherever a run appears; principal shapes;
  both zones labelled when both show; no score/approve/verify control for agent principals (all screens, FR-X-009);
  shadow marks; waiting items show who; Mod labels per platform; unknown enum values render; Community has no
  Enterprise controls. Verify: `V:rules`.
- [ ] T2202 Visual consistency sweep: every route in dark and light, empty, error and busy: page headers, paddings, card
  radius, focus ring and toasts identical across screens; no view-local copy of a primitive remains.
  `scripts/css_tokens_baseline.txt` is empty (T1101).
  Verify: `V:consistency`; `python scripts/check_css_tokens.py`; `python scripts/check_raw_colours.py`.
- [ ] T2203 Desktop widths (NFR-P7-13, D3): 1920, 1440, 1280 with no horizontal page scroll; 1024 usable (side panels
  collapse or overlay, boards scroll inside themselves). Verify: `V:widths`.
- [ ] T2204 [P] Keyboard and names (NFR-P7-12): every control reachable, visible focus, modal focus trap, accessible
  names; fix findings (QA-3 runs the axe scan). Verify: `V:keyboard`.
- [ ] T2205 Full run and handover: `python scripts/check_ui.py`, `npm run evidence -w @kroker/ui -- all`, one matrix
  screen → verdict → open gaps, `ui/app.md` clauses updated, v14 §15 backend rows with no UI surface confirmed, open CRs
  listed. Verify: `python scripts/verify.py`; the owner walks the v14 §0.1 demo path on MSW and accepts.

---

## Traceability: every v14 section → task

| v14 § | Tasks | v14 § | Tasks |
|---|---|---|---|
| §0, §0.1 | T1102, T1301, T2201, T2205 | §8.1–§8.4 | T2103 |
| §1, §1.1 | T1401, T1402, T1403 | §8.5 | T2005 |
| §1.2 | T1404 | §9 | T2104 |
| §1.3, §1.4 | T1403, T1401 | §10 | T2105 |
| §2.1 | T1501, T1502 | §11 | T1904 |
| §2.2 | T1503–T1506 | §12 | T1905 |
| §3 | T1601–T1603 | §13.1 | T1906, T1907 |
| §4.1 | T1701, T1702 | §13.2 | T1908 |
| §4.2 | T1703, T1704 | §13.3 | T1909 |
| §5.1 | T1801–T1803 | §14 | T2201 |
| §5.2 | T1804 | §15 | T2205 (backend map; no screen of its own) |
| §5.3 | T1805, T1806 | §16 | T1909, T1908, T2201 |
| §5.4 | T1901, T1902 | §17 | T2106, T2107 |
| §5.5 | T2001, T2002 | §6.1 / §6.2 | T1903 / T2003, T2004 |
| §7 (all) | T2101, T2102 | | |

Every `traceability.md` row marked `Component(FE)` has an owner task. The owner keeps the branch's test for that row
green, or writes it if none exists, and its report names the test file.

| FR | Owner | FR | Owner | FR | Owner |
|---|---|---|---|---|---|
| FR-X-009 | T2201, T2106 | FR-SH-004 | T1301, T1401 | FR-FAC-013 | T2102 |
| FR-X-010 | T1301 | FR-SH-006 | T1403 | FR-AGD-001 | T2103 |
| FR-X-011 | T1301, T2001, T2003, T2106 | FR-HOME-001 | T1501 | FR-AGD-002 | T2103 |
| FR-X-012 | T1403 | FR-CHT-008 | T1505 | FR-BLD-002 | T2105 |
| FR-X-013 | T1404 | FR-CHT-010 | T1506 | FR-AUT-006 | T1904 |
| FR-X-016 | T1301, T1602 | FR-WRK-006 | T1701, T1702 | FR-CON-013 | T1908 |
| FR-ID-043 | T1908 | FR-RUN-004 | T1804 | FR-BRN-012 | T2003, T2004 |
| FR-ID-050 | T1401, T1402 | FR-RD-013 | T1905 | FR-BRN-020 | T2004 |
| FR-ID-060 | T1908 | FR-RT-004 | T1401 | FR-SWM-030 | T2001 |
| FR-DEC-030 | T1601 | FR-FAC-010 | T2101 | FR-SWM-036 | T2002 |
| FR-LAB-014 | T2107 | | | | |

## Browser matrix

| Engine | Where | Gate |
|---|---|---|
| Chromium (Chrome) | CI and local | every task |
| Firefox | CI and local | every task |
| Edge | local or Windows runner, `FIDELITY_EDGE=1` | T2205 and QA-3 |
| Safari (macOS only, NFR-P7-13) | manual | QA-3, not this track |

Screenshot baselines are Chromium on Linux only; geometry and style assertions run in every engine.

## Dependencies, parallel work, order of delivery

- S0 → S1 → S2 are strictly serial and block everything. T1103 may run beside T1102.
- S3 blocks S4–S11. S4 blocks S5 onward. Inside a stage, `[P]` tasks have disjoint files.
- T1504 and T1602 share the decision card: T1602 first. T1602 therefore may start as soon as S3 is done.
- Parent before child (the parent mounts the child): T1601 → T1603, T2003 → T2004, T2106 → T2107.
- T1805 and T1806 need T1802. T2001 needs T1704 only for its end-to-end path.
- After S4, seats may take S6, S7, S8 in parallel; S9–S11 tasks are largely independent.
- **First checkpoint for the owner**: S0–S4 plus T1501–T1502 (tokens, harness, shell, Home) with evidence, **before**
  any further screen. If the shell and Home are not judged faithful, the method is fixed here and not 40 tasks later.
- **MVP** (US1 daily loop): S0–S7 and T1801–T1804.

| Story | Tasks | Independent test |
|---|---|---|
| US1 daily loop | S4, S5, S6 (T1601, T1602), S7 chain, T1801–T1804, T1903, T1905, T1906 | Home → composer → Inbox answer → Work → run view on MSW, each matching P |
| US2 factory and Lab | T1603, T1805, T1806, T1901, T1902, S11 | draft → measure → publish and the Lab tabs |
| US3 automations and reach | T1904, T1908, T1909 | template → automation row; connect an integration |
| US4 gateway and swarm | T1704, T1907, S10 | v14 §0.1 steps 1–5 |
| US5 hybrid | none of its own | FR-X-017 decode point stays (kept `classB.ts`) |
