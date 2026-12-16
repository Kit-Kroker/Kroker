"""Contract tests for scripts/check_css_tokens.py (027 T1101).

The script is the token-integrity gate (S1): given tree roots it scans
``.vue`` and ``.css`` files for ``var(--x)`` uses that resolve to no
declaration -- x is named in no ``tokens/tokens.css`` or ``app/theme.css``
under the roots, declared nowhere in the same file and set by no bound
inline style key -- unless the use carries its own fallback. Each
undefined use is reported as ``path: --name`` (posix, relative to
``--base``) and the run exits 1.

Ratchet: ``scripts/css_tokens_baseline.txt`` lists today's undefined uses,
one ``path: --name`` line each, generated once by ``--write-baseline``.
A use not in the baseline fails and a baseline line that no longer occurs
fails, so each screen task deletes its own lines and the file only
shrinks; T2202 requires it empty. ``node_modules`` and ``dist`` are not
scanned, a missing baseline file means empty, and a missing root must
fail rather than silently scan nothing.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_css_tokens.py"


def run_check(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(cwd),
    )
    if proc.returncode == 2 and "can't open file" in proc.stderr:
        pytest.fail(f"{SCRIPT.name} does not exist yet (T1101 RED): {proc.stderr.strip()}")
    return proc


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_roots(tmp_path: Path) -> tuple[Path, Path]:
    """The two shipped roots, repo-shaped, inside the tmp tree."""
    ui = tmp_path / "interfaces" / "ui" / "src"
    fe = tmp_path / "interfaces" / "dashboard" / "frontend" / "src"
    ui.mkdir(parents=True, exist_ok=True)
    fe.mkdir(parents=True, exist_ok=True)
    return ui, fe


def run_tree(
    tmp_path: Path, *extra: str, baseline: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run against the repo-shaped tmp tree with both roots.

    The baseline always points inside the tmp tree: a missing file
    exercises the empty-baseline rule, and the repo's own
    scripts/css_tokens_baseline.txt must never leak into a tmp run (once
    it exists, its lines would read as stale here).
    """
    ui, fe = make_roots(tmp_path)
    path = baseline if baseline is not None else tmp_path / "baseline.txt"
    return run_check(str(ui), str(fe), "--base", str(tmp_path), "--baseline", str(path), *extra)


# --- the gate --------------------------------------------------------------


def test_undefined_use_fails_with_path_and_name(tmp_path: Path) -> None:
    # One offending file per root: both roots are scanned, and the report
    # line is "path: --name", posix, relative to --base.
    ui, fe = make_roots(tmp_path)
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--status-missing); }\n</style>\n")
    write(fe / "features" / "B.css", ".y { border: 1px solid var(--also-missing); }\n")
    result = run_tree(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    out = result.stdout + result.stderr
    assert "interfaces/ui/src/components/A.vue: --status-missing" in out, out
    assert "interfaces/dashboard/frontend/src/features/B.css: --also-missing" in out, out


# --- what resolves a use ---------------------------------------------------


def test_token_from_tokens_css_resolves(tmp_path: Path) -> None:
    ui, _fe = make_roots(tmp_path)
    write(ui / "tokens" / "tokens.css", ":root {\n  --ink-primary: #fff;\n}\n")
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--ink-primary); }\n</style>\n")
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_token_from_theme_css_resolves(tmp_path: Path) -> None:
    ui, _fe = make_roots(tmp_path)
    write(ui / "app" / "theme.css", "html {\n  --link-quiet: #abc;\n}\n")
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--link-quiet); }\n</style>\n")
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_declaration_in_the_other_root_resolves(tmp_path: Path) -> None:
    # "any tokens/tokens.css or app/theme.css under the roots": a token
    # declared under the dashboard root resolves for the ui root.
    ui, fe = make_roots(tmp_path)
    write(fe / "tokens" / "tokens.css", ":root {\n  --shared-line: #333;\n}\n")
    write(
        ui / "components" / "A.vue", "<style>\n.x { border-color: var(--shared-line); }\n</style>\n"
    )
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_theme_css_use_reads_tokens_css(tmp_path: Path) -> None:
    # The real shape: app/theme.css only consumes; tokens.css declares.
    ui, _fe = make_roots(tmp_path)
    write(ui / "tokens" / "tokens.css", ":root {\n  --ground-1: #111;\n}\n")
    write(ui / "app" / "theme.css", "body {\n  background: var(--ground-1);\n}\n")
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_same_file_declaration_resolves(tmp_path: Path) -> None:
    ui, _fe = make_roots(tmp_path)
    write(
        ui / "components" / "Grid.vue",
        "<style>\n"
        ".grid { --cols: 3; grid-template-columns: repeat(var(--cols), 1fr); }\n"
        "</style>\n",
    )
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_bound_inline_style_key_resolves(tmp_path: Path) -> None:
    # Heatmap.vue's shape: the template sets the property per element with
    # :style="{ '--cols': n }"; the quoted '--x': key resolves the use.
    ui, _fe = make_roots(tmp_path)
    write(
        ui / "components" / "Grid.vue",
        "<template>\n  <div :style=\"{ '--cols': n }\" />\n</template>\n"
        "<style>\n.grid { grid-template-columns: repeat(var(--cols), 1fr); }\n</style>\n",
    )
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_fallback_passes(tmp_path: Path) -> None:
    ui, _fe = make_roots(tmp_path)
    write(
        ui / "components" / "A.vue",
        "<style>\n.x { border-radius: var(--radius-unknown, 6px); }\n</style>\n",
    )
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_nested_fallback_inner_use_is_still_checked(tmp_path: Path) -> None:
    # The outer use carries a fallback and is safe; the inner var() has no
    # fallback of its own and must still resolve.
    ui, _fe = make_roots(tmp_path)
    write(
        ui / "components" / "A.vue",
        "<style>\n.x { color: var(--outer-unknown, var(--inner-unknown)); }\n</style>\n",
    )
    result = run_tree(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    out = result.stdout + result.stderr
    assert "--inner-unknown" in out, out
    assert "--outer-unknown" not in out, out


def test_declaration_in_an_unnamed_css_does_not_resolve(tmp_path: Path) -> None:
    # Only tokens/tokens.css and app/theme.css declare for other files; a
    # random stylesheet's --x: is not a global source.
    ui, _fe = make_roots(tmp_path)
    write(ui / "styles" / "misc.css", ".wrap {\n  --shared: #123;\n}\n")
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--shared); }\n</style>\n")
    result = run_tree(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "interfaces/ui/src/components/A.vue: --shared" in (result.stdout + result.stderr), (
        result.stdout + result.stderr
    )


def test_uses_in_plain_css_are_checked(tmp_path: Path) -> None:
    # .css files are scanned for uses, not only for declarations.
    ui, _fe = make_roots(tmp_path)
    write(ui / "styles" / "plain.css", ".wrap {\n  color: var(--not-defined);\n}\n")
    result = run_tree(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "interfaces/ui/src/styles/plain.css: --not-defined" in (result.stdout + result.stderr), (
        result.stdout + result.stderr
    )


def test_declaration_in_another_vue_does_not_resolve(tmp_path: Path) -> None:
    # Same-file means the same file: a parent declaring the property for
    # its child does not resolve the child's use.
    ui, _fe = make_roots(tmp_path)
    write(ui / "components" / "Parent.vue", "<style>\n.p { --accent: #5af; }\n</style>\n")
    write(ui / "components" / "Child.vue", "<style>\n.c { color: var(--accent); }\n</style>\n")
    result = run_tree(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "interfaces/ui/src/components/Child.vue: --accent" in (result.stdout + result.stderr), (
        result.stdout + result.stderr
    )


# --- what is scanned -------------------------------------------------------


def test_non_vue_css_files_are_ignored(tmp_path: Path) -> None:
    ui, fe = make_roots(tmp_path)
    write(ui / "composables" / "useTheme.ts", "export const use = () => 'var(--nope)';\n")
    write(fe / "NOTES.md", "var(--nope)\n")
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_node_modules_and_dist_are_not_scanned(tmp_path: Path) -> None:
    ui, fe = make_roots(tmp_path)
    write(ui / "node_modules" / "pkg" / "x.vue", "<style>\n.a { color: var(--nope); }\n</style>\n")
    write(ui / "dist" / "bundle.css", ".a { color: var(--nope); }\n")
    write(fe / "features" / "sub" / "dist" / "y.css", ".b { color: var(--nope); }\n")
    result = run_tree(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_exclusion_is_path_segment_not_substring(tmp_path: Path) -> None:
    # A directory merely containing the name ("distributed") is scanned.
    ui, _fe = make_roots(tmp_path)
    write(ui / "distributed" / "x.css", ".a { color: var(--nope); }\n")
    result = run_tree(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "interfaces/ui/src/distributed/x.css: --nope" in (result.stdout + result.stderr), (
        result.stdout + result.stderr
    )


def test_missing_root_fails_loudly(tmp_path: Path) -> None:
    # A root that does not exist must fail the run, not silently scan
    # nothing; the failure names the root.
    ui, _fe = make_roots(tmp_path)
    missing = tmp_path / "interfaces" / "missing" / "src"
    result = run_check(str(ui), str(missing), "--base", str(tmp_path))
    assert result.returncode != 0, result.stdout + result.stderr
    assert "missing/src" in (result.stdout + result.stderr), result.stdout + result.stderr


# --- the baseline ratchet --------------------------------------------------


def test_baselined_use_passes(tmp_path: Path) -> None:
    ui, _fe = make_roots(tmp_path)
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--status-missing); }\n</style>\n")
    baseline = write(
        tmp_path / "known.txt",
        "interfaces/ui/src/components/A.vue: --status-missing\n",
    )
    result = run_tree(tmp_path, baseline=baseline)
    assert result.returncode == 0, result.stdout + result.stderr


def test_stale_baseline_line_fails(tmp_path: Path) -> None:
    # The ratchet: a line whose use no longer occurs fails even though the
    # remaining baseline lines still match, so the file only shrinks.
    ui, _fe = make_roots(tmp_path)
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--status-missing); }\n</style>\n")
    baseline = write(
        tmp_path / "known.txt",
        "interfaces/ui/src/components/A.vue: --status-missing\n"
        "interfaces/ui/src/components/Gone.vue: --ghost\n",
    )
    result = run_tree(tmp_path, baseline=baseline)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "interfaces/ui/src/components/Gone.vue: --ghost" in (result.stdout + result.stderr), (
        result.stdout + result.stderr
    )


def test_write_baseline_is_sorted_unique_and_round_trips(tmp_path: Path) -> None:
    # --zzz is used twice in one file (one line), --aaa in two files (two
    # lines); the written file is sorted and unique, and a plain run
    # against it passes.
    ui, fe = make_roots(tmp_path)
    write(
        ui / "components" / "A.vue",
        "<style>\n.a { color: var(--zzz); border-color: var(--zzz); }\n"
        ".b { color: var(--aaa); }\n</style>\n",
    )
    write(fe / "features" / "B.vue", "<style>\n.b { color: var(--aaa); }\n</style>\n")
    baseline = tmp_path / "written.txt"
    result = run_tree(tmp_path, "--write-baseline", baseline=baseline)
    assert result.returncode == 0, result.stdout + result.stderr
    expected = sorted(
        {
            "interfaces/ui/src/components/A.vue: --zzz",
            "interfaces/ui/src/components/A.vue: --aaa",
            "interfaces/dashboard/frontend/src/features/B.vue: --aaa",
        }
    )
    assert baseline.read_text(encoding="utf-8").splitlines() == expected
    assert run_tree(tmp_path, baseline=baseline).returncode == 0, (
        "written baseline must cover the uses"
    )


def test_write_baseline_on_a_clean_tree_writes_an_empty_file(tmp_path: Path) -> None:
    # The ratchet's end state (T2202): a clean tree writes an empty file.
    ui, _fe = make_roots(tmp_path)
    write(ui / "tokens" / "tokens.css", ":root {\n  --ink-primary: #fff;\n}\n")
    write(ui / "components" / "A.vue", "<style>\n.x { color: var(--ink-primary); }\n</style>\n")
    baseline = tmp_path / "written.txt"
    result = run_tree(tmp_path, "--write-baseline", baseline=baseline)
    assert result.returncode == 0, result.stdout + result.stderr
    assert baseline.read_text(encoding="utf-8").splitlines() == []


def test_base_flag_sets_the_reported_path_root(tmp_path: Path) -> None:
    # Paths are reported relative to --base, not to the scanned root or
    # the cwd, so baseline lines survive a different checkout layout.
    root = tmp_path / "sub" / "interfaces" / "ui" / "src"
    write(
        root / "components" / "A.vue", "<style>\n.x { color: var(--status-missing); }\n</style>\n"
    )
    result = run_check(
        str(root),
        "--base",
        str(tmp_path / "sub"),
        "--baseline",
        str(tmp_path / "baseline.txt"),
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "interfaces/ui/src/components/A.vue: --status-missing" in (
        result.stdout + result.stderr
    ), result.stdout + result.stderr


# --- the defaults ----------------------------------------------------------


def test_no_arguments_scan_the_two_default_roots() -> None:
    # No args must equal the explicit default roots against the repo's own
    # default baseline: same exit code, same report. Whatever state the
    # tree is in, only the two shipped roots may be reported.
    no_args = run_check()
    explicit = run_check("interfaces/ui/src", "interfaces/dashboard/frontend/src")
    for proc in (no_args, explicit):
        assert proc.returncode in (0, 1), proc.stdout + proc.stderr
    assert no_args.returncode == explicit.returncode, (
        f"no-args exit {no_args.returncode} != explicit exit {explicit.returncode}: "
        f"{no_args.stdout} vs {explicit.stdout}"
    )
    assert no_args.stdout == explicit.stdout, (
        f"no-args report differs from explicit roots:\n{no_args.stdout}\n---\n{explicit.stdout}"
    )
    for line in no_args.stdout.splitlines():
        assert line.startswith(("interfaces/ui/src", "interfaces/dashboard/frontend/src")), line
