# Gate-2 Sign-off

## Whole-set verification run

- **Date:** 2026-12-12 (`10:19:55`–`11:33:46` `+01:00`)
- **Tested commit:** `8cd24c865fbf114db93496c52ca5e57e23e7545d` (`8cd24c865f`, `fix(tests): T078 whole-set fixes` on branch `main`, clean working tree before and after the run). T078's closing commit adds only this file and ticks `.specify/specs/027-p7-console/tasks.md:165`.
- **Node runtime:** `v22.24.0` (`npm 10.9.9`), installed durably on `PATH` from the official Node.js Linux x64 release tarball (`node-v22.24.0-linux-x64.tar.xz`, SHA-256 verified against upstream `SHASUMS256.txt`) at `~/.local/node-v22.24.0` and linked via `~/.local/node` (backing `~/.local/bin/{node,npm,npx}`). This satisfies the `eval` extra's documented `Node >= 22.22` (`^22.22.2 || ^24.15.0 || >=26`) prerequisite for `promptfoo` (`0.127.0`).
- **Pre-run fixes landed in `8cd24c865f`:**
  - `tests/test_bench_ids.py`: scoped `os.environ.get` monkeypatch with `monkeypatch.context()` so pytest/logfire teardown reads (`CI`, `PY_COLORS`) survive.
  - `tests/durability/fixtures/priced_usage_pre_e74.json` and `tests/replay/fixtures/architect_provider_requests_pre_migration.json`: refreshed frozen durability fixtures against current provider usage accounting and additive `pydantic-ai` SDK metadata.
  - `scripts/check_ui.py` and `tests/test_check_ui.py`: skipped `--with-deps` for `playwright install chromium` on non-root Linux outside CI when stdin is non-interactive or Chromium is already cached, with regression tests.

### Command results

All four T078 commands executed sequentially against a clean checkout of `8cd24c865f` with `.venv/bin` first on `PATH` and exited `0`:

| # | Command | Exit | Elapsed | Summary |
|---|---|---:|---:|---|
| 1 | `python scripts/check_contracts.py` | `0` | `82.5s` | `check contracts ok: 11 of 11 steps` (`install`, `lint` [0 errors, 21 warnings], `bundle`, `examples`, `scenarios`, `permissions`, `roles`, `engine`, `parity`, `codegen` [54 Python / 5 TS / 2 MSW, 0 drift], `oasdiff` [report mode, 0 breaking changes]) |
| 2 | `python scripts/verify.py` | `0` | `3398.3s` | `all gates pass` (11/11 gates; see breakdown below) |
| 3 | `pytest -m docker tests/data_model -q` | `0` | `37.4s` | `25 passed`, `0 failed` |
| 4 | `pytest -m contract tests/schemathesis -q` | `0` | `912.4s` | `22 passed`, `192 subtests passed`, `2 skipped` (live-only without `KROKER_CONTRACT_BASE_URL`), `0 failed` |

### `python scripts/verify.py` gate breakdown (11/11 pass)

| Gate | Outcome |
|---|---|
| `ruff` | `All checks passed!` |
| `ruff-format` | `2429 files already formatted` |
| `file-size` | `scripts/check_file_size.py --full` exited `0` |
| `mypy` | `Success: no issues found in 529 source files` |
| `imports` | `Contracts: 3 kept, 0 broken.` |
| `pytest` | `10849 passed`, `17 skipped`, `0 failed` (includes `tests/test_bench_ids.py` and `tests/test_promptfoo_contract.py` on Node `v22.24.0` / `promptfoo 0.127.0`) |
| `pytest-temporal` | `265 passed`, `22 skipped`, `1 xfail`, `0 failed` (includes all 3 `tests/durability/` parity tests) |
| `ui` | All 11 sub-steps passed (`vitest-dashboard` 54 files / `1513 passed`, `playwright-browser` ok, `vitest-ui` 35 files / `187 passed`, `playwright` `143 passed`) |
| `contracts` | `check contracts ok: 11 of 11 steps` (0 codegen drift, 0 breaking changes) |
| `mcp` | All 5 sub-steps passed (`cargo-fmt`, `cargo-clippy`, `cargo-test` `30 passed`, `cargo-build-release`, `parity` `23 passed`) |
| `core-without-ee` | `10848 passed`, `18 skipped`, `0 failed` (`pytest exited with status 0` without `ee/`) |

*(Readiness checklist and track-owner / owner sign-off lines are added in T079; the post-sign-off handoff note and plan commitments are added in T080.)*
