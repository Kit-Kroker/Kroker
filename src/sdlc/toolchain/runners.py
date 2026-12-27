"""Recognise the test runner in a contract command (029, research R2).

Pure: no I/O, no shell. ``classify`` reads one command with a small
shell-aware lexer (quotes, comments, heredocs, ``$(...)``, redirections)
and sorts it into three kinds:

- ``test``: a known runner stands where the shell would execute it. The
  recorder is put in front of it and the verdict reads that runner's exit.
- ``whole``: a runner is visible but cannot be attached to (inside
  ``bash -c``, an argument of an unknown program, another stack's runner),
  or no stack was detected. The exit code of the whole command decides, as
  before 029.
- ``probe``: everything else. It never counts.

Calling a visible runner a probe would make failing tests read "no contract
test", so the ``whole`` kind is the safe side: unusual forms fail with a
reason and never pass by mistake.
"""

from __future__ import annotations

import re
from typing import NamedTuple

TEST = "test"
WHOLE = "whole"
PROBE = "probe"

_RUNNERS = frozenset({"pytest", "py.test", "tox", "nox"})
_MODULES = frozenset({"pytest", "py.test", "unittest", "tox", "nox"})
_PY = re.compile(r"(?:python|python3(?:\.\d+)*|py)")
_GO = "go"
# A visible runner of a stack Kroker cannot attach to.
_OTHER_ALONE = frozenset({"vitest", "jest", "mocha", "rspec", "phpunit"})
_OTHER_WITH = {
    "npm": (("test",), ("run", "test")),
    "pnpm": (("test",), ("run", "test")),
    "yarn": (("test",), ("run", "test")),
    "bun": (("test",),),
    "node": (("--test",),),
    "cargo": (("test",),),
    "dotnet": (("test",),),
    "mvn": (("test",), ("verify",), ("check",)),
    "maven": (("test",), ("verify",), ("check",)),
    "gradle": (("test",), ("verify",), ("check",)),
    "gradlew": (("test",), ("verify",), ("check",)),
}
# The recorder goes before these (the outer program).
_OUTER = frozenset({"uv", "poetry", "pdm", "hatch", "pipenv", "coverage"})
# The recorder goes after these, in front of the runner itself.
_PASSTHROUGH = frozenset({"env", "timeout", "nohup", "nice"})
_PASSTHROUGH_OPT_ARG = {"-u", "-C", "-S", "-k", "-s", "-n"}
# Options that make a runner a query, not a test run.
_NOT_RUN = frozenset({"--collect-only", "--co", "--version", "--help", "--fixtures", "--markers"})
_GO_NOT_RUN = frozenset({"-list"})
_PY_OPT_ARG = frozenset({"-X", "-W", "-Q", "-c", "--check-hash-based-pycs"})
_PY_VERSION = re.compile(r"-\d+(?:\.\d+)*")
# Programs whose arguments are plain text: a runner named behind one of
# these is a word (``pip install pytest``), not a test run.
_CONSUMERS = frozenset(
    {
        "pip",
        "pip3",
        "uv",
        "pipx",
        "conda",
        "mamba",
        "brew",
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "sed",
        "awk",
        "cut",
        "sort",
        "uniq",
        "wc",
        "head",
        "tail",
        "tee",
        "cat",
        "ls",
        "cd",
        "find",
        "rm",
        "cp",
        "mv",
        "mkdir",
        "chmod",
        "touch",
        "test",
        "[",
        "[[",
        "export",
        "source",
        ".",
        "git",
        "curl",
        "wget",
        "make",
        "which",
        "whereis",
        "apt-get",
        "apt",
        "npm",
        "pnpm",
        "yarn",
        "bun",
        "npx",
        "ruff",
        "mypy",
        "flake8",
        "pylint",
        "pyflakes",
        "black",
        "pre-commit",
        "echo",
        "printf",
        "go",
        # Compound-command keywords: the words after them are a word list.
        "if",
        "for",
        "while",
        "until",
        "case",
        "select",
        "function",
        "in",
        "time",
        "!",
        "then",
        "do",
        "else",
        "elif",
    }
)
_KEYWORDS_START = frozenset({"!", "time", "then", "do", "else", "elif", "exec", "command"})
_OPTION_KEYWORDS = frozenset({"time", "command", "exec"})
_KEYWORDS_LIST = frozenset({"if", "for", "while", "until", "case", "select", "function", "in"})
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_WS = " \t\r"
_OP_CHARS = ";&|()<>\n"
_OPS = (
    ";;&",
    "&&",
    "||",
    ";;",
    "|&",
    "<<<",
    "<<-",
    ">>",
    "<<",
    "<>",
    ">|",
    ">;",
    ">&",
    "<&",
    ";",
    "|",
    "&",
    "(",
    ")",
    "<",
    ">",
)
_REDIRECT = frozenset({"<", ">", ">>", "<>", "<<<", ">|", ">;", "<<", "<<-"})
_BASENAME = re.compile(r"[/\\]")


class Recognised(NamedTuple):
    kind: str
    recorder_at: tuple[int, ...]
    reason: str


class _Tok(NamedTuple):
    op: bool
    start: int
    text: str
    value: str
    quoted: bool
    partial: bool


def _base(name: str, depth: int = 0) -> str:
    return _BASENAME.split(name)[-1]


def _is_py(name: str) -> bool:
    return _PY.fullmatch(_base(name)) is not None


def _skip_arith(s: str, i: int, opener: int) -> int:
    """i points at the opener (2 or 3 chars); return the index after its
    matching ``))``. ``<<`` inside is arithmetic, never a heredoc."""
    n = len(s)
    count = 0
    j = i + opener
    while j < n:
        if s[j] == "(":
            count += 1
        elif s[j] == ")":
            if count == 0 and j + 1 < n and s[j + 1] == ")":
                return j + 2
            count -= 1
        j += 1
    return n


def _heredoc_end(s: str, i: int, delim: str, strip: bool) -> int:
    """i is just past the newline that starts the body."""
    n = len(s)
    while i < n:
        j = s.find("\n", i)
        j = n if j < 0 else j
        line = s[i:j]
        if (line.lstrip("\t") if strip else line) == delim:
            return min(j + 1, n)
        i = j + 1
    return n


def _lex(s: str) -> list[_Tok]:
    toks: list[_Tok] = []
    i = 0
    n = len(s)
    heredocs: list[tuple[str, bool]] = []
    while i < n:
        ch = s[i]
        if ch in _WS:
            i += 1
            continue
        if ch == "\\" and i + 1 < n and s[i + 1] == "\n":
            i += 2
            continue
        if ch == "\n":
            toks.append(_Tok(True, i, "\n", "", False, False))
            i += 1
            while heredocs and i < n:
                delim, strip = heredocs.pop(0)
                i = _heredoc_end(s, i, delim, strip)
            continue
        if ch == "#":
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if s.startswith("$((", i) or (s.startswith("((", i) and (not toks or toks[-1].op)):
            i = _skip_arith(s, i, 2 if s[i] == "(" else 3)
            continue
        if ch == "(":
            toks.append(_Tok(True, i, "(", "", False, False))
            i += 1
            continue
        if ch.isdigit() and i + 1 < n and s[i + 1] in "<>":
            i += 1  # an IO number (2>&1): part of the redirection
            continue
        op = next((o for o in _OPS if s.startswith(o, i)), None)
        if op is not None:
            j = i + len(op)
            if op in ("<<", "<<-"):
                # The delimiter is not a word of the command.
                while j < n and s[j] in " \t":
                    j += 1
                k = j
                if k < n and s[k] in "'\"":
                    end = s.find(s[k], k + 1)
                    end = n if end < 0 else end
                    delim = s[k + 1 : end]
                    j = min(end + 1, n)
                elif k < n and s[k] == "\\":
                    k += 1
                    j = k
                    while j < n and s[j] not in _WS + _OP_CHARS:
                        j += 1
                    delim = s[k:j]
                else:
                    j = k
                    while j < n and s[j] not in _WS + _OP_CHARS:
                        j += 1
                    delim = s[k:j]
                heredocs.append((delim, op == "<<-"))
                toks.append(_Tok(True, i, op, "", False, False))
                i = j
                continue
            if op in (">&", "<&"):
                while j < n and s[j].isdigit():
                    j += 1
            toks.append(_Tok(True, i, op, "", False, False))
            i = j
            continue
        if ch in "{}" and (i + 1 == n or s[i + 1] in _WS + _OP_CHARS):
            toks.append(_Tok(True, i, ch, "", False, False))
            i += 1
            continue
        # A word, possibly broken by a command substitution.
        start = i
        parts: list[str] = []
        quoted = False
        partial = False
        while i < n and s[i] not in _WS + _OP_CHARS:
            c = s[i]
            if c == "\\":
                if i + 1 < n and s[i + 1] == "\n":
                    i += 2
                    continue
                parts.append(s[i + 1 : i + 2])
                i += 2
                continue
            if c == "'":
                j = s.find("'", i + 1)
                j = n if j < 0 else j
                parts.append(s[i + 1 : j])
                quoted = True
                i = j + 1
                continue
            if c == '"':
                i += 1
                quoted = True
                while i < n and s[i] != '"':
                    if s.startswith("$(", i):
                        break
                    if s.startswith("$((", i):
                        i = _skip_arith(s, i, 3)
                        parts.append("0")
                        continue
                    if s[i] == "\\" and i + 1 < n:
                        parts.append(s[i + 1])
                        i += 2
                        continue
                    if s[i] == "`":
                        j = s.find("`", i + 1)
                        i = n if j < 0 else j + 1
                        parts.append("x")
                        continue
                    parts.append(s[i])
                    i += 1
                if i < n and s[i] == '"':
                    i += 1
                continue
            if s.startswith("$(", i):
                partial = True
                break
            if c == "`":
                j = s.find("`", i + 1)
                i = n if j < 0 else j + 1
                parts.append("x")
                quoted = True
                continue
            parts.append(c)
            i += 1
        toks.append(_Tok(False, start, s[start:i], "".join(parts), quoted, partial))
        if partial:
            toks.append(_Tok(True, i, "(", "", False, False))
            i += 2
    return toks


def _words_after(toks: list[_Tok], k: int) -> list[_Tok]:
    """The plain words after position k, up to the next operator."""
    out: list[_Tok] = []
    for t in toks[k:]:
        if t.op:
            break
        out.append(t)
    return out


def _queried(words: list[_Tok], not_run: frozenset[str]) -> bool:
    """Whether the words hold a query option (``--collect-only``...) as an
    option: not inside quotes, and not after ``--``."""
    for w in words:
        if w.quoted:
            continue
        if w.value == "--":
            return False
        if w.value in not_run:
            return True
    return False


def _match_py(words: list[_Tok]) -> str | None:
    """``python -m <test module>``: the module name, else None."""
    k = 0
    while k < len(words):
        w = words[k].value
        if w == "-m":
            mod = words[k + 1].value if k + 1 < len(words) else ""
            if mod not in _MODULES or _queried(words[k + 2 :], _NOT_RUN):
                return None
            return mod
        if w in _PY_OPT_ARG or _PY_VERSION.fullmatch(w):
            k += 2
            continue
        if w.startswith("-") and not w.startswith("--"):
            k += 1
            continue
        return None
    return None


def _runner_in(words: list[_Tok], offset: int = 0) -> bool:
    """Whether ``words`` (a command's words) are a test run."""
    if not words:
        return False
    name = _base(words[0].value)
    rest = words[1 + offset :]
    if name in _RUNNERS:
        return not _queried(rest, _NOT_RUN)
    if _is_py(name):
        return _match_py(rest) is not None
    return (
        name == _GO
        and bool(rest)
        and rest[0].value == "test"
        and not _queried(rest[1:], _GO_NOT_RUN)
    )


def _other_stack(words: list[_Tok]) -> bool:
    if not words:
        return False
    name = _base(words[0].value)
    if name in _OTHER_ALONE:
        return True
    forms = _OTHER_WITH.get(name)
    if not forms:
        return False
    args = [w.value for w in words[1:]]
    return any(args[: len(f)] == list(f) for f in forms)


def _windows(name: str) -> bool:
    return "\\" in name


def _command_words(toks: list[_Tok], k: int) -> list[_Tok]:
    return [toks[k], *_words_after(toks, k + 1)]


def _resolve(toks: list[_Tok], k: int) -> tuple[int, list[_Tok]]:
    """Follow env/timeout/nohup/nice to the program they start."""
    while k < len(toks):
        words = _command_words(toks, k)
        name = _base(words[0].value)
        if name not in _PASSTHROUGH or len(words) < 2:
            return k, words
        j = 1
        while j < len(words):
            w = words[j].value
            if w in _PASSTHROUGH_OPT_ARG:
                j += 2
            elif w.startswith("-") or _ASSIGN.match(w):
                j += 1
            else:
                break
        if j >= len(words):
            return k, words
        if name == "timeout":
            j += 1  # the duration
        if j >= len(toks) or toks[j].op:
            return k, words
        k = k + j
    return k, []


def _chain(toks: list[_Tok], k: int) -> tuple[str, int | None]:
    """Classify the simple command whose program token is ``toks[k]``:
    (TEST, recorder offset) or (PROBE, None)."""
    words = _command_words(toks, k)
    if not words:
        return PROBE, None
    raw = words[0].text
    name = _base(words[0].value)
    if _windows(raw):
        bare = _base(raw.removesuffix(".exe"))
        if bare in _RUNNERS or _is_py(bare):
            return WHOLE, None
        return PROBE, None
    k, words = _resolve(toks, k)
    if not words:
        return PROBE, None
    name = _base(words[0].value)
    at = toks[k].start
    if name in _OUTER:
        if len(words) < 2 or words[1].value != "run":
            return PROBE, None
        if name == "coverage":
            rest = words[2:]
            for j, w in enumerate(rest):
                if w.value == "-m" and j + 1 < len(rest):
                    mod = rest[j + 1].value
                    if mod in _MODULES and not _queried(rest[j + 2 :], _NOT_RUN):
                        return TEST, at
            return PROBE, None
        # uv run --extra dev pytest: the first runner in the words is the
        # program uv starts.
        for j in range(2, len(words)):
            if _runner_in(words[j:]):
                return TEST, at
        return PROBE, None
    if _other_stack(words):
        return WHOLE, None
    if _runner_in(words):
        return TEST, at
    return PROBE, None


class _Frame:
    __slots__ = ("start", "target", "program")

    def __init__(self, start: bool) -> None:
        self.start = start
        self.target = False
        self.program: str | None = None


def classify(command: str, *, stack_detected: bool = True) -> Recognised:
    if not stack_detected:
        return Recognised(WHOLE, (), "no stack detected")
    toks = _lex(command)
    frames = [_Frame(True)]
    offsets: list[int] = []
    whole: str | None = None
    seen: set[int] = set()  # id of tokens that were program words
    for idx, t in enumerate(toks):
        f = frames[-1]
        if t.op:
            if t.text == "(":
                frames.append(_Frame(True))
                continue
            if t.text == ")" and len(frames) > 1:
                frames.pop()
                continue
            f.start = True
            f.target = t.text in _REDIRECT
            if f.start:
                f.program = None
            continue
        if f.target:
            f.target = False
            seen.add(id(t))
            continue
        if not f.start:
            continue
        v = t.value
        if v in _KEYWORDS_LIST:
            f.program = v
            continue
        if v in _KEYWORDS_START or (v.startswith("-") and f.program in _OPTION_KEYWORDS):
            if v in _OPTION_KEYWORDS:
                f.program = v
            continue
        if _ASSIGN.match(v) or t.partial or (t.quoted and not v):
            if _ASSIGN.match(v):
                f.program = None
            continue
        f.start = False
        seen.add(id(t))
        kind, at = _chain(toks, idx)
        if kind == WHOLE:
            whole = whole or _base(t.value) + ": another stack or a Windows path"
            f.program = "unknown"
            continue
        if kind == TEST and at is not None:
            offsets.append(at)
        f.program = _base(t.value)
    if offsets:
        return Recognised(TEST, tuple(sorted(set(offsets))), "")
    if whole is not None:
        return Recognised(WHOLE, (), whole)
    # A runner that is only visible: inside another shell's string, or as
    # an argument of a program Kroker does not know to be plain text.
    frames = [_Frame(True)]
    for t in toks:
        f = frames[-1]
        if t.op:
            if t.text == "(":
                frames.append(_Frame(True))
                continue
            if t.text == ")" and len(frames) > 1:
                frames.pop()
                continue
            f.start = True
            f.target = t.text in _REDIRECT
            if f.start:
                f.program = None
            continue
        if f.target:
            f.target = False
            continue
        if f.start:
            f.start = False
            v = t.value
            if v in _KEYWORDS_LIST:
                f.program = v
                continue
            if v in _KEYWORDS_START or (v.startswith("-") and f.program in _OPTION_KEYWORDS):
                if v in _OPTION_KEYWORDS:
                    f.program = v
                else:
                    f.program = None
                continue
            if _ASSIGN.match(v) or t.partial or (t.quoted and not v):
                if _ASSIGN.match(v):
                    f.program = None
                continue
            f.program = _base(v)
            continue
        if f.program in _CONSUMERS or f.program is None or _is_py(f.program):
            continue
        for piece in re.split(r"[\n;&|]+", t.value):
            ws = piece.split()
            if not ws:
                continue
            words = [_Tok(False, 0, w, w, False, False) for w in ws]
            if _runner_in(words) or _other_stack(words) or _base(ws[0]) in _RUNNERS:
                return Recognised(WHOLE, (), "a runner inside another shell or program")
    return Recognised(PROBE, (), "no test runner in this command")


def insert_recorder(command: str, recorder: str) -> str:
    """The command with ``recorder`` and a space put in front of every
    runner. Nothing else in the text changes."""
    at = classify(command).recorder_at
    out = command
    for off in sorted(at, reverse=True):
        out = out[:off] + recorder + " " + out[off:]
    return out
