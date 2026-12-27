# CR: visual consistency sweep (T2202)

Judgement calls made while unifying the screens, and what was left alone.

## Unified

- Page titles render through `PageHeader` on the thirteen titled screens. Home, the chat
  title and the swarm goal keep their own `h1`: v14 draws them differently.
- Screen, tab and panel loading, empty and error lines render through
  `shared/StateNote.vue`: 13px, `--ink-muted`, errors `--status-failed`, `status` and
  `alert` roles.
- The Factory scope switch and the pipeline picker are `SegmentedControl`; the automation
  and agent-field switches are `ToggleSwitch`.
- Brain idle tabs read `--ink-secondary`, as v14 draws them.
- Keyboard focus is visible on the chat and Home composers, both decision answer fields
  and the graph canvas.
- Factory, Agents now says when the catalog read fails instead of showing an empty list.

## Differences kept because v14 draws them

Each is pinned by that screen's fidelity spec.

- Title offset: 24px on Factory, Lab, Brain and Artifacts, 28px elsewhere.
- Card radius and padding vary by card kind (8 to 16px).
- Tab weight: Factory idle tabs are 400 and the active one 600; Lab and Brain tabs are 500.
- The empty chat invitation, the new-work gates box and the dashed empty cards are not
  state lines.

## Hand-rolled controls not replaced by a primitive (owner's call)

The task asks for no view-local copy of a primitive. These are look-alikes: swapping them
would change what v14 draws.

- **Buttons.** Most screens set their own padding and radius from the prototype (4x10 r6,
  5x10 r7, 7x12 r7, 8x14 r8 and others). `Button` has three sizes. The chat card's primary
  is weight 600 against `Button`'s 500, and the decision card's danger button has a red
  border.
- **Factory tabs.** `TabBar` hides a zero count (TAB_BAR-3); Factory counts an inventory
  and shows it.
- **Lab and Brain tabs**, the Lab view switch and the builder's bordered switch differ in
  weight, fill or shape from `TabBar`, `SegmentedControl` and `ToggleSwitch`.
- `Surface`, `Field`, `FilterChip` and `Tag` are not adopted by the screens for the same
  reason.

Closing this would mean new `Button` sizes and `TabBar` options taken from v14, then a
migration with each screen's fidelity spec as the guard.

## Checked, no change

- The expanded automation history line spans the table from the second column (T2201
  visual note). v14 has no history expansion; the full-width row matches the go-live error
  row beside it.
