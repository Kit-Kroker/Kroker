# 027-p7-console — Quickstart: validating the phase-2 deliverable

How to prove the contract set and toolchain are ready for gate 2. Commands
run from the repository root after `uv sync --frozen --extra dev` and `npm
ci` (workspaces include `api/`).

## 1. One command for the whole contract set

```bash
python scripts/check_contracts.py
```

Expected: every step prints `ok` — redocly lint with Kroker rules on the
four documents; bundle; examples validate against their schemas and every
response class has one; every `x-kroker-scenario` is a spec `AS-…` id and
every API-facing `AS-…` id has an example or a recorded exemption; every
permission is in `api/permissions.yaml` and every oracle permission is
used; the agent role table writes only the agent zone; engine contracts
match the ingest schema; Python and TypeScript codegen regenerate with no
diff; oasdiff reports (before the `api-v1.0.0` tag) or finds no breaking
change (after it).

## 2. The pieces on their own

| Check | Command | Expected |
|---|---|---|
| Lint plugin rules | `npm -w api test` | every rule passes its good fixture and fails its bad one |
| Contract unit checks | `pytest tests/contracts -q` | green (scenario ids, oracle, role table, queue map, DDL annotations, `dec_` round trip, hint drift, parity coverage) |
| Import boundaries | `lint-imports` | all contracts kept |
| MSW coverage | `npm -w interfaces/dashboard/frontend test -- src/api/generated/msw` | every operation answered from its `ok` example |
| Schemathesis self-test | `pytest -m contract tests/schemathesis -q` | the harness passes against the examples stub |
| Emitted-vs-contract | `pytest tests/contracts/test_diff_emitted.py -q` | identical fixture passes, drifted fixture fails |
| DDL and grants | `pytest -m docker tests/data_model -q` | DDL applies; `kroker_agent` cannot write `system` |
| Core without `ee/` | `python scripts/check_core_without_ee.py` | fast tier green with `ee/` deleted |
| Everything CI runs | `python scripts/verify.py` | `all gates pass` |

## 3. Gate-2 walk-through (owner and track owners)

1. Run §1 and the `verify.py` line; both green.
2. Open `api/CHANGELOG.md`: the 1.0.0 entry lists every document.
3. Each track owner reads the set against `plan.md` §Gate-2 readiness and
   signs `.specify/specs/027-p7-console/gate2-signoff.md`.
4. The orchestrator tags `api-v1.0.0`; from then oasdiff fails on any
   breaking change and changes go through change control.
