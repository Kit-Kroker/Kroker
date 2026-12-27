# Tokens Component

Design system colour, type, spacing and radius tokens exported by `@kroker/ui`,
in two themes. Dark is declared on `:root` and is the default; light is
declared on `[data-theme='light']`, set on `<html>` by the application.

Values come from the canvas at `records/2026-09-23-design-foundations/`:
three grounds (`--ground-shell`, `--ground-canvas`, `--ground-raised`),
two lines, four inks (`--ink-primary`, `--ink-secondary`, `--ink-muted`,
`--ink-inverse`), five statuses with a tint each (`--status-done`,
`running`, `waiting`, `failed`, `idle`), one overlay shadow and one
backdrop. The v5 canvas pass (018) adds four names in both themes:
`--ground-node` (canvas node fill), `--grid-dot` (the dot grid),
`--edge` (wires and connectors) and `--ink-dim` (a fifth ink, dimmer
than `--ink-muted`, for de-emphasised canvas labels). Theme-invariant
scales: `--text-xs..xl` (11/12/13/15/17),
`--space-1..5` (4/8/12/16/24), `--radius-sm/md/lg` (4/8/12), and the two
Plex families. The v14 canvas adds steps named by their value
(`--text-9-5`, `--radius-7`, `--width-900`), `--radius-round` and four
weights; the full mapping is in "v14 literal map" below. There is no brand accent: the primary action is inverse ink.

The design system owns token definitions and variable names; components and
applications own their layout and structure, consuming tokens through `var(--*)`.
The application owns which theme is active.

Both families ship at all four `--weight-*` values (400/500/600/700) from
`fonts.css`, so no weight is synthesized by the browser.

## Requirements

### TOKENS-1
Every declared token in the design system resolves to a non-empty value. [FR-1404]

### TOKENS-2
No component stylesheet ships a bare hex color literal outside the token palette. [FR-1404]

### TOKENS-3
Every colour, shadow and backdrop token declared on `:root` is also declared
under `[data-theme='light']`, so switching theme never leaves a token on its
dark value. [FR-1404]

### TOKENS-4
Pass-two names (`--ground-0..5`, `--ink-tertiary`, `--accent*`,
`--status-blocked`, …) are declared only as `var()` aliases of pass-three
tokens, and are removed one release after this change. [FR-1404]

### TOKENS-5
Every value the v14 canvas uses twice or more for type size, radius or weight,
and every layout width used by three or more screens, is a declared token;
numeric steps are named by their value. [FR-1404]

## Failure modes

An undeclared token variable reference falls back to CSS initial value or breaks
visual presentation. Missing token declarations fail presentation testing (TOKENS-1).
Bare hex literals in component stylesheets fail presentation testing (TOKENS-2).
A colour added to `:root` alone renders its dark value in light theme (TOKENS-3).

A scale step with the wrong value shifts every consumer and fails the token
spec (TOKENS-5).

## v14 literal map

Counts are uses in the v14 canvas (`P`, a local reference that is not in this
repository), taken by script from CSS declarations and from the data that
feeds them. A value used once stays a literal in its component. Colour
literals outside the palette take the nearest token (`--line-strong`,
`--status-waiting-tint`).

### Type sizes

| P literal | count | first use | token |
|---|---|---|---|
| 9px | 2 | P:897 | `--text-9` |
| 9.5px | 3 | P:1476 | `--text-9-5` |
| 10px | 8 | P:336 | `--text-10` |
| 10.5px | 32 | P:78 | `--text-10-5` |
| 11px | 1 | P:1649 | `--text-xs` |
| 11.5px | 23 | P:140 | `--text-11-5` |
| 12px | 4 | P:72 | `--text-sm` |
| 12.5px | 28 | P:185 | `--text-12-5` |
| 13px | 5 | P:67 | `--text-md` |
| 13.5px | 18 | P:682 | `--text-13-5` |
| 14px | 38 | P:57 | `--text-14` |
| 15px | 7 | P:88 | `--text-lg` |
| 16px | 23 | P:134 | `--text-16` |
| 18px | 8 | P:399 | `--text-18` |
| 19px | 2 | P:425 | `--text-19` |
| 20px | 5 | P:1293 | `--text-20` |
| 22px | 3 | P:1173 | `--text-22` |
| 24px | 14 | P:677 | `--text-24` |
| 30px | 2 | P:1882 | `--text-30` |
| 48px | 1 | P:708 | `--text-48` |

### Radii

| P literal | count | first use | token |
|---|---|---|---|
| 1px | 2 | P:1614 | `--radius-1` |
| 2px | 21 | P:36 | `--radius-2` |
| 3px | 4 | P:1262 | `--radius-3` |
| 4px | 1 | P:5042 | `--radius-sm` |
| 5px | 17 | P:20 | `--radius-5` |
| 6px | 76 | P:122 | `--radius-6` |
| 7px | 93 | P:35 | `--radius-7` |
| 8px | 49 | P:57 | `--radius-md` |
| 9px | 54 | P:34 | `--radius-9` |
| 10px | 55 | P:40 | `--radius-10` |
| 11px | 1 | P:360 | literal (used once) |
| 12px | 18 | P:156 | `--radius-lg` |
| 14px | 13 | P:713 | `--radius-14` |
| 16px | 3 | P:733 | `--radius-16` |
| 26px | 1 | P:332 | literal (used once) |
| 50% | 35 | P:76 | `--radius-round` |

### Font weights

| P literal | count | first use | token |
|---|---|---|---|
| 400 | 7 | P:72 | `--weight-regular` |
| 500 | 73 | P:72 | `--weight-medium` |
| 600 | 232 | P:35 | `--weight-semibold` |
| 700 | 5 | P:86 | `--weight-bold` |

### Layout widths (three or more screens)

| P literal | count | screens | first use | token |
|---|---|---|---|---|
| 460px | 3 | 3 | P:2024 | `--width-460` |
| 560px | 5 | 3 | P:778 | `--width-560` |
| 900px | 7 | 6 | P:682 | `--width-900` |
| 980px | 3 | 3 | P:1724 | `--width-980` |
| 1000px | 10 | 3 | P:875 | `--width-1000` |
| 1100px | 8 | 5 | P:711 | `--width-1100` |
