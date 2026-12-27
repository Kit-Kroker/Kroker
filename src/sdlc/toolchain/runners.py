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
_OUTER_OPT_ARG = frozenset(
    {
        "--extra",
        "--with",
        "--project",
        "--python",
        "--index",
        "--refresh-package",
        "--package",
        "-p",
        "-P",
        "--group",
    }
)
# The recorder goes after these, in front of the runner itself.
_PASSTHROUGH = frozenset({"env", "timeout", "nohup", "nice"})
_PASSTHROUGH_OPT_ARG = {"-u", "-C", "-S", "-k", "-s", "-n"}
# Options that make a runner a query, not a test run.
_NOT_RUN = frozenset({"--collect-only", "--co", "--version", "--help", "--fixtures", "--markers"})
_GO_NOT_RUN = frozenset({"-list"})
# Interpreter options that take the next word as their value.
_PY_OPT_ARG = frozenset({"-X", "-W", "-Q", "--check-hash-based-pycs"})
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
        "poetry",
        "pdm",
        "hatch",
        "pipenv",
        "coverage",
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
_OP_CHARS = ";&|()<>\n"
_WS = " \t\r"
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
_TARGET_OPS = frozenset({"<", ">", ">>", "<>", "<<<", ">|", ">;"})
_BASENAME = re.compile(r"[/\\]")


class Recognised(NamedTuple):
    kind: str
    recorder_at: tuple[int, ...]
    reason: str


class Op(NamedTuple):
    text: str


class Word(NamedTuple):
    start: int  # offset of the word in the command
    text: str  # raw
    value: str  # without quotes
    quoted: bool  # any quoted part
    substs: tuple[list[Tok], ...]  # the token streams of each $(...) inside


Tok = Op | Word


def _base(name: str) -> str:
    return _BASENAME.split(name)[-1]


def _is_py(name: str) -> bool:
    return _PY.fullmatch(name) is not None


def _skip_arith(s: str, i: int, opener: int) -> int:
    """i points at the opener; return the index after its matching ``))``.
    ``<<`` inside is arithmetic, never a heredoc."""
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


def _heredoc_delim(s: str, j: int) -> tuple[int, str]:
    """Read the delimiter that follows ``<<``; return (index after, text)."""
    n = len(s)
    while j < n and s[j] in " \t":
        j += 1
    k = j
    if k < n and s[k] in "'\"":
        end = s.find(s[k], k + 1)
        end = n if end < 0 else end
        return min(end + 1, n), s[k + 1 : end]
    if k < n and s[k] == "\\":
        k += 1
    j = k
    while j < n and s[j] not in _WS + _OP_CHARS:
        j += 1
    return j, s[k:j]


def _scan(s: str, i: int, closer: str | None) -> tuple[list[Tok], int]:
    """Tokenize from i until `closer` (")" inside a substitution) or the
    end. Returns the tokens and the index just past the closer."""
    toks: list[Tok] = []
    heredocs: list[tuple[str, bool]] = []
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in _WS:
            i += 1
            continue
        if ch == "\\" and s[i + 1 : i + 2] == "\n":
            i += 2
            continue
        if closer == ")" and ch == ")":
            return toks, i + 1
        if ch == "\n":
            toks.append(Op("\n"))
            i += 1
            while heredocs and i < n:
                delim, strip = heredocs.pop(0)
                i = _heredoc_end(s, i, delim, strip)
            continue
        if ch == "#":  # a comment starts only at a word boundary
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if s.startswith("$((", i):
            start = i
            i = _skip_arith(s, i, 3)
            toks.append(Word(start, s[start:i], "0", False, ()))
            continue
        if s.startswith("((", i) and (
            not toks or (isinstance(toks[-1], Op) and toks[-1].text not in _TARGET_OPS)
        ):
            i = _skip_arith(s, i, 2)
            continue
        if ch == "(":
            inner, i = _scan(s, i + 1, ")")
            toks.append(Op("("))
            toks.extend(inner)
            toks.append(Op(")"))
            continue
        if ch.isdigit() and s[i + 1 : i + 2] in "<>":
            i += 1  # an IO number (2>&1): part of the redirection
            continue
        op = next((o for o in _OPS if s.startswith(o, i)), None)
        if op is not None:
            j = i + len(op)
            if op in ("<<", "<<-"):
                j, delim = _heredoc_delim(s, j)
                heredocs.append((delim, op == "<<-"))
            elif op in (">&", "<&"):
                while j < n and s[j].isdigit():
                    j += 1
            toks.append(Op(op))
            i = j
            continue
        if ch in "{}" and s[i + 1 : i + 2] in ("", " ", "\t", "\n", ";", ")", "|", "&"):
            toks.append(Op(ch))
            i += 1
            continue
        # A word. Its $(...) parts become sub-streams of their own.
        start = i
        parts: list[str] = []
        quoted = False
        substs: list[list[Tok]] = []
        while i < n and s[i] not in _WS + _OP_CHARS:
            c = s[i]
            if c == "\\":
                if s[i + 1 : i + 2] == "\n":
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
                quoted = True
                i += 1
                while i < n and s[i] != '"':
                    if s.startswith("$((", i):
                        i = _skip_arith(s, i, 3)
                        parts.append("0")
                    elif s.startswith("$(", i):
                        inner, i = _scan(s, i + 2, ")")
                        substs.append(inner)
                    elif s[i] == "\\" and i + 1 < n:
                        parts.append(s[i + 1 : i + 2])
                        i += 2
                    elif s[i] == "`":
                        j = s.find("`", i + 1)
                        i = n if j < 0 else j + 1
                        parts.append("x")
                    else:
                        parts.append(s[i])
                        i += 1
                i += 1  # the closing quote
                continue
            if s.startswith("$(", i):
                inner, i = _scan(s, i + 2, ")")
                substs.append(inner)
                continue
            if c == "`":
                j = s.find("`", i + 1)
                i = n if j < 0 else j + 1
                parts.append("x")
                quoted = True
                continue
            parts.append(c)
            i += 1
        toks.append(Word(start, s[start:i], "".join(parts), quoted, tuple(substs)))
    return toks, i


def _command_words(stream: list[Tok], idx: int) -> list[Word]:
    """The words of the simple command whose program is ``stream[idx]``,
    redirections and their targets left out, up to the next separator."""
    out: list[Word] = []
    skip_target = False
    for t in stream[idx:]:
        if isinstance(t, Op):
            if t.text in _TARGET_OPS:
                skip_target = True
            elif t.text not in ("<<", "<<-", ">&", "<&"):
                break
            continue
        if skip_target:
            skip_target = False
            continue
        out.append(t)
    return out


def _queried(words: list[Word], not_run: frozenset[str]) -> bool:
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


def _match_py(words: list[Word]) -> str | None:
    """``python -m <test module>``: the module name, else None."""
    k = 0
    while k < len(words):
        w = words[k].value
        if w == "-m":
            mod = words[k + 1].value if k + 1 < len(words) else ""
            if mod not in _MODULES or _queried(words[k + 2 :], _NOT_RUN):
                return None
            return mod
        if w == "-c" or w.startswith("--"):
            # A script on the command line ends the interpreter's options;
            # anything after it belongs to that script.
            if w in _PY_OPT_ARG:
                k += 2
                continue
            return None
        if w.startswith("-"):
            k += 2 if w in _PY_OPT_ARG else 1
            continue
        return None
    return None


def _runner_in(words: list[Word]) -> bool:
    """Whether ``words`` (a command's words) are a test run."""
    if not words:
        return False
    name = _base(words[0].value)
    rest = words[1:]
    if name in _RUNNERS:
        return not _queried(rest, _NOT_RUN)
    if _is_py(name):
        return _match_py(rest) is not None
    return (
        name == "go"
        and bool(rest)
        and rest[0].value == "test"
        and not _queried(rest[1:], _GO_NOT_RUN)
    )


def _other_stack(words: list[Word]) -> bool:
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


def _resolve(words: list[Word]) -> int:
    """Follow env/timeout/nohup/nice to the index of the program they
    start (0 when the command does not start with one of them)."""
    k = 0
    while k < len(words) and _base(words[k].value) in _PASSTHROUGH:
        j = k + 1
        while j < len(words):
            w = words[j].value
            if w in _PASSTHROUGH_OPT_ARG:
                j += 2
            elif w.startswith("-") or _ASSIGN.match(w):
                j += 1
            else:
                break
        if _base(words[k].value) == "timeout":
            j += 1  # the duration
        if j >= len(words):
            return k
        k = j
    return k


def _chain(stream: list[Tok], idx: int) -> tuple[str, int]:
    """Classify the simple command whose program is ``stream[idx]``:
    (kind, recorder offset)."""
    words = _command_words(stream, idx)
    first = words[0]
    if "\\" in first.text:
        bare = _base(first.text.removesuffix(".exe"))
        if bare in _RUNNERS or _is_py(bare):
            return WHOLE, 0
        return PROBE, 0
    k = _resolve(words)
    name = _base(words[k].value)
    at = words[k].start
    if name in _PASSTHROUGH:
        return PROBE, 0  # nothing behind the wrapper
    if name in _OUTER:
        if k + 1 >= len(words) or words[k + 1].value != "run":
            return PROBE, 0
        j = k + 2
        if name == "coverage":
            # coverage run [--options] -m pytest: the module is the runner
            return (TEST, words[k].start) if _mod_runner(words[j:]) else (PROBE, 0)
        while j < len(words) and words[j].value.startswith("-"):
            j += 2 if words[j].value in _OUTER_OPT_ARG else 1
        at = words[k].start
        if j >= len(words):
            return PROBE, 0
        return (TEST, at) if _runner_in(words[j:]) else (PROBE, 0)
    if _other_stack(words[k:]):
        return WHOLE, 0
    if _runner_in(words[k:]):
        return TEST, at
    return PROBE, 0


def _mod_runner(words: list[Word]) -> bool:
    """``coverage run -m pytest``: the module the wrapper runs."""
    for j, w in enumerate(words):
        if w.value == "-m" and j + 1 < len(words):
            mod = words[j + 1].value
            if mod in _MODULES and not _queried(words[j + 2 :], _NOT_RUN):
                return True
    return False


def classify(command: str, *, stack_detected: bool = True) -> Recognised:
    """Sort one contract command into test, whole or probe."""
    if not stack_detected:
        return Recognised(WHOLE, (), "no stack detected")
    stream, _ = _scan(command, 0, None)
    found: list[int] = []
    whole: str | None = None
    args: list[tuple[Word, str | None]] = []

    def walk(tokens: list[Tok]) -> None:
        nonlocal whole
        start = True
        target = False
        program: str | None = None
        for t in tokens:
            if isinstance(t, Op):
                if t.text in _TARGET_OPS:
                    target = start
                    continue
                if t.text in ("<<", "<<-", ">&", "<&"):
                    continue
                start, target, program = True, False, None
                continue
            for sub in t.substs:
                walk(sub)
            if target:
                target = False
                continue
            v = t.value
            if not start:
                args.append((t, program))
                if v == "in":  # `for x in ...; do`: a word list follows
                    program = "in"
                continue
            if v in _KEYWORDS_LIST or v in _KEYWORDS_START:
                program = v
                continue
            if v.startswith("-") and program in _OPTION_KEYWORDS:
                continue
            if _ASSIGN.match(v) or (t.substs and not v):
                program = None
                continue
            start = False
            program = _base(v)
            idx = next(i for i, x in enumerate(tokens) if x is t)
            kind, at = _chain(tokens, idx)
            if kind == TEST:
                found.append(at)
            elif kind == WHOLE:
                whole = whole or f"{program}: another stack's runner or a Windows path"

    walk(stream)
    if found:
        return Recognised(TEST, tuple(sorted(set(found))), "")
    if whole is not None:
        return Recognised(WHOLE, (), whole)
    # A runner that is only visible: inside another shell's string, or as
    # an argument of a program Kroker does not know to be plain text.
    for word, program in args:
        if program in _CONSUMERS or program is None or _is_py(program):
            continue
        for piece in re.split(r"[\n;&|]+", word.value):
            ws = [_word(w) for w in piece.split()]
            if ws and (_runner_in(ws) or _other_stack(ws) or _base(ws[0].value) in _RUNNERS):
                return Recognised(WHOLE, (), "a runner inside another shell or program")
    return Recognised(PROBE, (), "no test runner in this command")


def _word(text: str) -> Word:
    return Word(0, text, text, False, ())


def insert_recorder(command: str, recorder: str) -> str:
    """The command with ``recorder`` and a space put in front of every
    runner. Nothing else in the text changes."""
    at = classify(command).recorder_at
    out = command
    for off in sorted(at, reverse=True):
        out = out[:off] + recorder + " " + out[off:]
    return out
