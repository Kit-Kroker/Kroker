"""The Node gate's contract (spec C §9)."""

import sys
from pathlib import Path
from types import SimpleNamespace

from scripts.check_ui import STEPS, main


def test_skips_cleanly_when_npm_is_absent(monkeypatch):
    monkeypatch.setattr("scripts.check_ui.shutil.which", lambda _: None)
    assert main([]) == 0


def test_says_so_loudly_when_it_skips(monkeypatch, capsys):
    monkeypatch.setattr("scripts.check_ui.shutil.which", lambda _: None)
    main([])
    assert "SKIPPED" in capsys.readouterr().out


def test_every_step_is_a_workspace_aware_npm_invocation():
    # 018 05aafb8e: STEPS entries are FULL commands (the raw-colours step
    # runs the interpreter), so npm steps lead with the npm token itself.
    for _, args in STEPS:
        if args[0] == "npm":
            assert args[1] in {"ci", "run", "exec"}, args
        else:
            assert args[0] == sys.executable, f"non-npm step must run python: {args}"


def test_css_tokens_step_runs_the_token_gate_right_after_raw_colours():
    # 027 T1101: the token-integrity gate joins the wrapper beside
    # raw-colours — both are cheap static scans that must run before any
    # build output exists to mask them.
    labels = [label for label, _ in STEPS]
    assert "css-tokens" in labels, f"no css-tokens step in the wrapper: {labels}"
    assert labels.index("css-tokens") == labels.index("raw-colours") + 1, (
        f"css-tokens must sit right after raw-colours: {labels}"
    )
    args = next(args for label, args in STEPS if label == "css-tokens")
    assert args == [
        sys.executable,
        str(Path(__file__).resolve().parents[1] / "scripts" / "check_css_tokens.py"),
    ], f"css-tokens must run scripts/check_css_tokens.py under the interpreter: {args}"


def test_fidelity_step_runs_right_after_playwright():
    # T1109: the fidelity tier runs in chromium AND firefox as a wrapper step
    # beside the smoke playwright tier.
    labels = [label for label, _ in STEPS]
    assert "fidelity" in labels, f"no fidelity step in the wrapper: {labels}"
    assert labels.index("fidelity") == labels.index("playwright") + 1, (
        f"fidelity must sit right after playwright: {labels}"
    )
    args = next(args for label, args in STEPS if label == "fidelity")
    assert args == ["npm", "run", "test:fidelity", "--workspace", "@kroker/ui"], (
        f"fidelity must run npm run test:fidelity --workspace @kroker/ui: {args}"
    )


def test_ci_invokes_this_script_and_runs_npm_only_as_npm_ci():
    ci = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    runs = [ln.split("run:", 1)[1].strip() for ln in ci.splitlines() if "run:" in ln]
    assert any("check_ui.py" in r for r in runs), "ci.yml must invoke the wrapper"
    assert not any(r.startswith("npx") for r in runs), (
        "a bare npx run: line breaks tests/test_verify.py parity"
    )
    assert not any(r.startswith("npm") and r != "npm ci" for r in runs), (
        "a bare npm run: line breaks tests/test_verify.py parity; only `npm ci` is setup"
    )


def test_ci_runs_the_ui_track_daily():
    # T1109 / constitution: CI checks every track daily — the ui track has
    # been push-only so far.
    ci = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "schedule:" in ci, "ci.yml has no schedule: trigger"


def test_root_pw_config_ignores_the_fidelity_tree():
    # T1109: fidelity specs run under fidelity/playwright.config.ts (chromium
    # and firefox); the root config must not collect them a second time.
    cfg = Path("interfaces/ui/playwright.config.ts").read_text(encoding="utf-8")
    assert "testIgnore" in cfg, "ui/playwright.config.ts sets no testIgnore"
    assert "fidelity" in cfg, "ui/playwright.config.ts testIgnore must cover fidelity/**"


def test_ui_package_has_the_fidelity_scripts():
    # T1109: test:fidelity drives the two-engine tier; evidence writes the
    # P-beside-app PNGs for review.
    pkg = Path("interfaces/ui/package.json").read_text(encoding="utf-8")
    assert '"test:fidelity"' in pkg, "ui/package.json needs a test:fidelity script"
    assert '"evidence"' in pkg, "ui/package.json needs an evidence script"


# --- T2 (sbatch-2026-10-19): explicit vitest --testTimeout under load -------
#
# vitest's default per-test budget is 5000 ms. Under the npm wrapper in
# kroker-dev the 006 SG-2 fire timed the same static import-graph test out
# 3/3 while a direct `npx vitest run` passed 374/374 twice — jsdom
# environment setup alone took ~30 s there (matrix:
# .workspace/tmp/executor-006-SG2-report.md), so the wrapper must forward
# an explicit per-test timeout instead of relying on the default. The flag
# rides AFTER the bare `--` separator (npm consumes flags before it; only
# what follows reaches the vitest CLI — the same forwarding
# playwright-browser already uses). The timeout is a wrapper concern: the
# vitest configs and test files stay untouched.


def _timeout_flags(args: list[str]) -> list[str]:
    """The explicit ``--testTimeout=<ms>`` tokens in a step's npm argv."""
    return [t for t in args if t.startswith("--testTimeout=")]


def test_both_vitest_steps_carry_an_explicit_per_test_timeout():
    # >= 30000 clears the worst observed jsdom setup; <= 300000 keeps the
    # flag a hang detector rather than a hang allowance.
    vitest = [(label, args) for label, args in STEPS if label.startswith("vitest")]
    assert {label for label, _ in vitest} == {"vitest-dashboard", "vitest-ui"}, (
        "expected exactly the two vitest steps; the timeout contract below "
        f"is written against them, found {[name for name, _ in vitest]}"
    )
    for label, args in vitest:
        flags = _timeout_flags(args)
        assert flags, (
            f"step {label!r} forwards no --testTimeout=<ms>: the vitest default "
            "5000 ms times jsdom-heavy files out under wrapper + container load "
            "(006 SG-2 fire, 3/3 vs 374/374 direct)"
        )
        assert len(flags) == 1, f"step {label!r} carries {flags}; expected exactly one"
        value = int(flags[0].split("=", 1)[1])
        assert 30_000 <= value <= 300_000, (
            f"step {label!r} forwards --testTimeout={value}: outside "
            "[30000, 300000] — below the worst observed env setup or no "
            "longer a hang detector"
        )


def test_only_the_two_vitest_steps_carry_the_timeout_flag():
    # The flag is a load mitigation for the two vitest steps; no other
    # gate's shape changes with it.
    carrying = {label for label, args in STEPS if _timeout_flags(args)}
    assert carrying == {"vitest-dashboard", "vitest-ui"}, (
        f"steps carrying --testTimeout: {sorted(carrying)}; expected exactly "
        "the two vitest steps and no others"
    )
    for label, args in STEPS:
        if args[0] == "npm":
            assert args[1] in {"ci", "run", "exec"}, f"step {label!r} lost its npm verb"
        if label.startswith("vitest"):
            # tests/test_verify.py reduces a command to its first two
            # non-launcher tokens — these must stay [run, test] or the
            # wrapper parity check breaks.
            assert args[1:3] == ["run", "test"], (
                f"step {label!r} starts {args[:3]}; must stay ['npm', 'run', 'test']"
            )


def test_forwarded_timeout_sits_after_the_npm_separator(monkeypatch):
    # End-to-end invocation shape: with npm resolved to a fake path and
    # subprocess.run recorded, the vitest invocations must carry the flag
    # BEHIND the bare `--` — before it npm would consume the flag itself
    # and vitest would keep its 5000 ms default.
    calls: list[list[str]] = []

    def _record(argv, *a, **k):
        calls.append(list(argv))
        return SimpleNamespace(returncode=0)

    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "unused")  # keep main() hermetic
    monkeypatch.setattr("scripts.check_ui.shutil.which", lambda _: r"C:\fake\npm.cmd")
    monkeypatch.setattr("scripts.check_ui.subprocess.run", _record)

    assert main([]) == 0
    assert len(calls) == len(STEPS), "expected one recorded invocation per step"
    for (label, _args), argv in zip(STEPS, calls, strict=True):
        if not label.startswith("vitest"):
            continue
        assert argv[:1] == [r"C:\fake\npm.cmd"], "steps run through the resolved npm path"
        flags = _timeout_flags(argv)
        assert flags, (
            f"the recorded {label!r} invocation forwards no --testTimeout=<ms>; "
            f"vitest never sees the wrapper's timeout: {argv}"
        )
        assert "--" in argv, (
            f"the recorded {label!r} invocation has no bare -- separator for "
            f"npm to forward through: {argv}"
        )
        assert argv.index(flags[0]) > argv.index("--"), (
            f"step {label!r} passes {flags[0]!r} before the bare -- separator; "
            "npm consumes it there and vitest keeps its 5000 ms default"
        )


def _run_main_capturing_calls(monkeypatch) -> dict[str, list[str]]:
    calls: dict[str, list[str]] = {}
    labels = [label for label, _ in STEPS]
    idx = 0

    def _record(argv, *a, **k):
        nonlocal idx
        calls[labels[idx]] = list(argv)
        idx += 1
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("scripts.check_ui.shutil.which", lambda _: "/usr/bin/npm")
    monkeypatch.setattr("scripts.check_ui.subprocess.run", _record)
    assert main([]) == 0
    return calls


def test_playwright_browser_skips_with_deps_on_non_root_linux_when_cached_or_noninteractive(
    monkeypatch, tmp_path
):
    monkeypatch.setattr("scripts.check_ui.sys.platform", "linux")
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr("scripts.check_ui.os.geteuid", lambda: 1000, raising=False)
    (tmp_path / "chromium-1243").mkdir()
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))

    calls = _run_main_capturing_calls(monkeypatch)
    pw_cmd = calls["playwright-browser"]
    assert pw_cmd == [
        "/usr/bin/npm",
        "exec",
        "--",
        "playwright",
        "install",
        "chromium",
        "firefox",
    ]


def test_playwright_browser_keeps_with_deps_in_ci(monkeypatch, tmp_path):
    monkeypatch.setattr("scripts.check_ui.sys.platform", "linux")
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr("scripts.check_ui.os.geteuid", lambda: 1000, raising=False)
    (tmp_path / "chromium-1243").mkdir()
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))

    calls = _run_main_capturing_calls(monkeypatch)
    pw_cmd = calls["playwright-browser"]
    assert pw_cmd == [
        "/usr/bin/npm",
        "exec",
        "--",
        "playwright",
        "install",
        "--with-deps",
        "chromium",
        "firefox",
    ]
