"""The control plane's events documents against the contract's rules (T053): the rows H05 to H10 of
`.workspace/tmp/2026-12-03-p7-T053-contract.md`, Part D, on the path file
`api/control-plane/paths/events.yaml`, its problem schemas under
`api/control-plane/components/schemas/events/` and its examples under
`api/examples/control-plane/events/`. The examples are frame text: each frame is parsed here and its
`data:` line held to core's `EventHint` (F-T53-2). They take the reader of `test_events.py` by name.
The rows that need the operation open on the premise `len(operations(root, "events")) == 1`; a file
or a directory a row needs and the tree does not hold fails that row by an assertion naming it.
"""

import json
import re
from pathlib import Path
from typing import Any

import jsonschema

from tests.contracts.test_events import (
    CORE,
    EXAMPLES,
    MARKER,
    ROOT,
    _base,
    _body_node,
    _counted,
    _example_files,
    _find,
    _header,
    _inline,
    _media,
    _named,
    _prop,
    _refers,
    _response_at,
    _responses,
    _target_of,
    _wrapped,
    load,
)

FRAME_ID = re.compile(r"^id: (\d+)$")
FRAME_EVENT = re.compile(r"^event: (\S+)$")
FRAME_DATA = re.compile(r"^data: (.*)$")
CASE_STATUS = re.compile(r"-(\d{3})$")
PROBLEMS = (
    ("401", "Problem401Unauthenticated", "unauthenticated"),
    ("422", "Problem422ValidationFailed", "validation_failed"),
)
STREAM = "events_streamHints"


def _frames(value: str) -> tuple[list[tuple[int, str, dict[str, Any]]], list[str]]:
    """The frames of an SSE value: each frame's `id:`, `event:` and `data:` lines parsed, and the
    problems found in the text (a line out of shape, a `data:` line that is not a JSON object)."""
    frames: list[tuple[int, str, dict[str, Any]]] = []
    problems: list[str] = []
    for index, block in enumerate(value.strip("\n").split("\n\n")):
        lines = block.split("\n")
        if len(lines) != 3:
            problems.append(f"frame {index} has {len(lines)} lines, not id, event and data")
            continue
        identity = FRAME_ID.match(lines[0])
        event = FRAME_EVENT.match(lines[1])
        data = FRAME_DATA.match(lines[2])
        if identity is None or event is None or data is None:
            problems.append(f"frame {index} is not an id, an event and a data line")
            continue
        try:
            parsed = json.loads(data.group(1))
        except json.JSONDecodeError:
            problems.append(f"frame {index} holds no JSON in its data line")
            continue
        if not isinstance(parsed, dict):
            problems.append(f"frame {index} holds a JSON value that is not an object")
            continue
        frames.append((int(identity.group(1)), event.group(1), parsed))
    return frames, problems


def _value_of(file: Path) -> str | None:
    """The `value` of an example file as text; None when it holds no string."""
    value = load(file).get("value")
    return value if isinstance(value, str) else None


def _hint() -> dict[str, Any]:
    """core's EventHint with every $ref inlined: the union the frames' data lines are held to."""
    return _inline({"$ref": "#/EventHint"}, CORE)


def _member(hint: dict[str, Any], kind: Any) -> dict[str, Any] | None:
    """The member of the union whose `type` is the const `kind`; None when no member is."""
    for member in hint.get("oneOf", []):
        if (
            isinstance(member, dict)
            and _prop(member.get("properties", {}), "type").get("const") == kind
        ):
            return member
    return None


def _own_example(operation: dict[str, Any], status: str, code: str) -> list[str]:
    """The failures of a problem response's example (D7): it names ONE example, a $ref to a file of
    the events examples directory, whose `code` is the response's own."""
    answer = _response_at(operation, status, ROOT)
    media = _media(answer[0]) if answer is not None and isinstance(answer[0], dict) else None
    node = media[1] if media is not None else None
    examples = node.get("examples") if isinstance(node, dict) else None
    where = f"the {status} response"
    if not isinstance(examples, dict) or len(examples) != 1:
        return [f"{where} does not name ONE example: {examples!r}"]
    ref = next(iter(examples.values()))
    target = ref.get("$ref") if isinstance(ref, dict) else None
    if not isinstance(target, str):
        return [f"{where}'s example is not a $ref"]
    file, _ = _target_of(target, _base(ROOT))
    if not file.is_file() or file.parent != EXAMPLES.resolve():
        return [f"{where}'s example names no events example: {target}"]
    value = load(file).get("value")
    wrote = value.get("code") if isinstance(value, dict) else None
    if wrote != code:
        return [f"{where}'s example {file.name} holds code {wrote!r}, not {code}"]
    return []


# H05 — D7, F-T53-2, F-T53-14: each STREAM example file - events_streamHints.ok.yaml and
# events_streamHints.resumed.yaml, the two the 200 carries - its value is a STRING; every frame
# parses - an id: line of a non-negative integer, an event: line, one data: line of JSON, a blank
# line between frames; each data: line validates against core's EventHint (the union by its oneOf
# and discriminator). A file the tree does not hold is the row's failure, by an assertion naming it.
def test_h05_each_example_is_frame_text_whose_data_holds_an_event_hint() -> None:
    failures: list[str] = []
    files = [EXAMPLES / f"{STREAM}.{case}.yaml" for case in ("ok", "resumed")]
    validator = jsonschema.Draft202012Validator(_hint())
    walked = 0
    for file in files:
        if not file.is_file():
            failures.append(f"{file.name} is absent from the events examples directory")
            continue
        walked += 1
        value = _value_of(file)
        if value is None:
            failures.append(f"{file.name}: value is not a string")
            continue
        frames, problems = _frames(value)
        failures.extend(f"{file.name}: {problem}" for problem in problems)
        if not frames:
            failures.append(f"{file.name} holds no frame")
        for _, _, data in frames:
            for error in validator.iter_errors(data):
                failures.append(f"{file.name}: data fails EventHint: {error.message}")
    if walked == 0:
        failures.insert(0, "the stream's example files walked are empty")
    assert failures == []


# H06 — D7, the model's rule (hints.py:6): each frame: id: EQUALS the hint's sequence; event: EQUALS
# the hint's type; NO field of the hint holds free text - every string is an id, a type or a
# date-time (a field whose schema is a const, a pattern, a date-time or class D). Frames
# walked empty is a failure first.
def test_h06_each_frame_carries_its_sequence_and_type_and_no_free_text() -> None:
    failures: list[str] = []
    walked = 0
    hint = _hint()
    for file in _example_files(ROOT):
        value = _value_of(file)
        if value is None:
            continue
        frames, _ = _frames(value)
        for frame_id, event, data in frames:
            walked += 1
            if frame_id != data.get("sequence"):
                failures.append(f"{file.name}: id {frame_id} is not the hint's sequence")
            if event != data.get("type"):
                failures.append(f"{file.name}: event {event!r} is not the hint's type")
            member = _member(hint, data.get("type"))
            if member is None:
                failures.append(f"{file.name}: type {data.get('type')!r} is no member's const")
                continue
            props = member.get("properties", {})
            for name, held in data.items():
                if not isinstance(held, str):
                    continue
                prop = _prop(props, name)
                admitted = (
                    "const" in prop
                    or "pattern" in prop
                    or prop.get("format") == "date-time"
                    or prop.get(MARKER) == "D"
                )
                if not admitted:
                    failures.append(f"{file.name}: field {name} holds free text")
    if walked == 0:
        failures.insert(0, "the frames walked are empty")
    assert failures == []


# H07 — D7, FR-RT-003: the ok file: TWO frames of TWO types, their id: in order; x-kroker-scenario
# AS-RT-01 on its root. The resumed file: x-kroker-scenario AS-RT-02; its first frame's id: EQUALS
# the header example's value plus one. Premise: the row reads the operation's header example.
def test_h07_the_ok_file_has_two_frames_and_the_resumed_file_resumes() -> None:
    found = _counted(ROOT, "events")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", "/events")
    header = _header(op, "Last-Event-ID", base) if op is not None else None
    example = header.get("example") if header is not None else None
    ok = EXAMPLES / f"{STREAM}.ok.yaml"
    resumed = EXAMPLES / f"{STREAM}.resumed.yaml"
    if not ok.is_file():
        failures.append(f"{ok.name} is absent from the events examples directory")
    else:
        document = load(ok)
        value = document.get("value")
        frames, problems = _frames(value) if isinstance(value, str) else ([], [])
        failures.extend(problems)
        if document.get("x-kroker-scenario") != "AS-RT-01":
            failures.append(f"{ok.name} names scenario {document.get('x-kroker-scenario')!r}")
        if len(frames) != 2:
            failures.append(f"{ok.name} holds {len(frames)} frames, not two")
        else:
            if frames[0][1] == frames[1][1]:
                failures.append(f"{ok.name}'s two frames share the type {frames[0][1]!r}")
            if not frames[0][0] < frames[1][0]:
                failures.append(
                    f"{ok.name}'s ids {frames[0][0]} and {frames[1][0]} are not in order"
                )
    if not resumed.is_file():
        failures.append(f"{resumed.name} is absent from the events examples directory")
    else:
        document = load(resumed)
        value = document.get("value")
        frames, problems = _frames(value) if isinstance(value, str) else ([], [])
        failures.extend(problems)
        if document.get("x-kroker-scenario") != "AS-RT-02":
            failures.append(f"{resumed.name} names scenario {document.get('x-kroker-scenario')!r}")
        if not frames:
            failures.append(f"{resumed.name} holds no frame")
        elif not isinstance(example, int) or frames[0][0] != example + 1:
            failures.append(
                f"{resumed.name}'s first id is {frames[0][0]}, not the header example {example} "
                "plus one"
            )
    assert failures == []


# H08 — D3, F-T53-3: the parameter Last-Event-ID, a HEADER, not required, its schema EQUAL to
# {integer, int64, minimum 0}, and an example. Premise: the row reads the operation.
def test_h08_the_header_is_an_optional_int64_minimum_zero_with_an_example() -> None:
    found = _counted(ROOT, "events")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", "/events")
    if op is None:
        failures.append("no GET /events operation")
    else:
        header = _header(op, "Last-Event-ID", base)
        if header is None:
            failures.append("the operation takes no Last-Event-ID header")
        else:
            if header.get("in") != "header":
                failures.append(f"Last-Event-ID is in {header.get('in')!r}, not header")
            if header.get("required") is True:
                failures.append("Last-Event-ID is REQUIRED")
            schema = _inline(header.get("schema"), base)
            wanted = {"type": "integer", "format": "int64", "minimum": 0}
            if schema != wanted:
                failures.append(f"Last-Event-ID's schema is {schema!r}, not {wanted!r}")
            if "example" not in header:
                failures.append("Last-Event-ID carries no example")
    assert failures == []


# H09 — D6, D7: the two problem schemas of events/: each allOf of core's Problem and an object;
# status a const (401, 422); code an ENUM of exactly one REGISTERED code (unauthenticated,
# validation_failed), x-open-enum true; each is $ref'd from its response; and that response names
# ONE example, a $ref to a file of the events directory whose code is the response's own. Premise:
# the row reads the operation's responses.
def test_h09_the_two_problem_schemas_wrap_core_and_each_is_referenced_by_its_response() -> None:
    found = _counted(ROOT, "events")
    failures: list[str] = []
    op = _find(found, "GET", "/events")
    registry = load(CORE).get("ProblemCode", {}).get("enum")
    registered = {str(code) for code in registry} if isinstance(registry, list) else set()
    for status, name, code in PROBLEMS:
        wrapped = _wrapped(ROOT, name)
        if wrapped is None:
            failures.append(f"components/schemas/events/{name}.yaml holds no {name} mapping")
            continue
        body, file = wrapped
        members = [m for m in body.get("allOf", []) if isinstance(m, dict)]
        if not any(_refers(member, file, CORE, "/Problem") for member in members):
            failures.append(f"{name} does not wrap core's Problem by allOf")
        obj = next((m for m in members if "properties" in m), {})
        props = obj.get("properties", {})
        status_const = _prop(props, "status").get("const")
        if status_const != int(status):
            failures.append(f"{name}'s status const is {status_const!r}, not {status}")
        codes = _prop(props, "code")
        if codes.get("enum") != [code]:
            failures.append(f"{name}'s code enum is {codes.get('enum')!r}, not [{code}]")
        if codes.get("x-open-enum") is not True:
            failures.append(f"{name}'s code is not x-open-enum: true")
        if code not in registered:
            failures.append(f"{name}'s code {code} is not a registered ProblemCode")
        if op is None:
            failures.append("no GET /events operation")
            continue
        node = _body_node(op, status, ROOT)
        target = _named(ROOT, name).resolve()
        if node is None or not _refers(node[0], node[1], target, f"/{name}"):
            failures.append(f"the {status} response is not a $ref to {name}")
        failures.extend(_own_example(op, status, code))
    assert failures == []


# H10 — D7: every response with content has a non-empty examples map of $refs to files of the
# events examples directory; the 200's case is named exactly ok; each file's case names a response
# the operation declares (a trailing status token, else the 2xx of the one 200). Premise: the row
# reads the operation's responses. A walk of no response with content is a failure first.
def test_h10_the_examples_are_referenced_and_named_for_their_responses() -> None:
    found = _counted(ROOT, "events")
    base = _base(ROOT)
    failures: list[str] = []
    walked = 0
    for method, path, op in found:
        declared = set(_responses(op))
        for status in sorted(declared):
            answer = _response_at(op, status, ROOT)
            if answer is None or not isinstance(answer[0], dict):
                continue
            media = _media(answer[0])
            if media is None:
                continue
            walked += 1
            _, node = media
            examples = node.get("examples") if isinstance(node, dict) else None
            where = f"{method} {path} {status}"
            if not isinstance(examples, dict) or not examples:
                failures.append(f"{where} holds no examples map")
                continue
            if status == "200" and "ok" not in examples:
                failures.append(f"{where} names no case ok")
            for case, ref in examples.items():
                target = ref.get("$ref") if isinstance(ref, dict) else None
                if not isinstance(target, str):
                    failures.append(f"{where} case {case} is not a $ref")
                    continue
                file, _ = _target_of(target, base)
                if not file.is_file() or file.parent != EXAMPLES.resolve():
                    failures.append(f"{where} case {case} names no events example: {target}")
                    continue
                token = CASE_STATUS.search(str(case))
                named = token.group(1) if token is not None else "200"
                if named not in declared:
                    failures.append(f"{where} case {case} names {named}, which is not declared")
    if walked == 0:
        failures.insert(0, "the responses with content walked are empty")
    assert failures == []
