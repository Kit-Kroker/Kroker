"""Q407: no data path crosses between projects of one company. NFR-P7-07; AS-ID-02, AS-CHT-04.

AS-ID-02 is generated from the contract, not hand-listed. The generator walks the bundled
control-plane contract (`scripts.contracts.bundle`, as Q203 does) and sorts every GET operation:

- `query`: a list operation with a `project` (or `project_id`) query parameter. The contract's
  convention, api/CONVENTIONS.md "Data scope": every list is project-scoped for the calling
  principal, and the parameter narrows it. Called with the other caller's project id.
- `path`: a read whose path carries `{project_id}`, such as `/projects/{project_id}/quotas`.
  Called with the other caller's project id.
- `item`: a list operation with no parameter, called as "All projects". The check is by value:
  any `prj_` project id in any item that belongs to the other caller is a leak.
- counters: a `<prefix>/counters` operation, checked against the listing at `<prefix>`.

The contract carries no `x-kroker-project-scope` marker. The scope is the parameters above and
the `prj_` ids in bodies, so the generator follows those. A list operation whose path also
takes an id (`/runs/{run_id}/decisions`) is not called: its id must come from a parent listing,
and that is named in the report rather than guessed here.

A leak is a 200 whose items name a foreign project, or a 200 list with any item when the caller
has no membership there, or an object 200 that carries a foreign project id. A refusal (403 or
404) is correct. A 200 object without a foreign id is not counted as a leak.

AS-CHT-04: a thread whose visibility is "Only people here" (`participants_only`) is absent from a
project member's list and read. The search leg needs a chat search operation, which the
control-plane contract does not have today. The test completes its other legs and then skips by
name on that leg.

Artifacts (Q401's): `stack.json` (its `baseURL`) and `principals.json` (each persona's bearer
token and project names). The project ids come from each caller's own `/projects` listing.
Without the stack the module skips by name, and it never passes silently.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.qa_track.stack.api import Client, origin_of
from tests.qa_track.stack.driver import STATE_DIR
from tests.qa_track.stack.seed import PRINCIPALS_FILE, STACK_FILE

pytestmark = pytest.mark.qa_stack

PROJECT_ID = re.compile(r"prj_[A-Za-z0-9]+")
PROJECT_PARAMS = ("project", "project_id")
REFUSALS = frozenset({403, 404})
MAX_PAGES = 50
# The operations the generator must find, so a broken walk fails loudly instead of covering
# nothing: a run list and its counters, a decision list, a chat list, and a per-project read.
MUST_COVER = (
    "work_listRuns",
    "work_getRunCounters",
    "decisions_listDecisions",
    "chat_listThreads",
    "projects_listMembers",
)
PAIRS = (("ann", "ben"), ("ben", "ann"))


@dataclass(frozen=True)
class ScopedOperation:
    operation_id: str
    method: str
    path: str
    kind: str  # "query", "path", or "item"
    param: str | None


def _resolve(document: Mapping[str, Any], node: Any) -> Any:
    depth = 0
    while isinstance(node, dict) and "$ref" in node:
        if depth > 20:
            raise ValueError(f"a $ref chain of more than 20 hops at {node['$ref']}")
        current: Any = document
        for part in node["$ref"].lstrip("#/").split("/"):
            current = current[part]
        node = current
        depth += 1
    return node


def _ok_schema(document: Mapping[str, Any], operation: Mapping[str, Any]) -> Any:
    response = operation.get("responses", {}).get("200")
    if response is None:
        return None
    media = _resolve(document, response).get("content", {}).get("application/json")
    if media is None:
        return None
    return _resolve(document, media.get("schema", {}))


def _is_list(document: Mapping[str, Any], schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    items = _resolve(document, (schema.get("properties") or {}).get("items"))
    return isinstance(items, dict) and items.get("type") == "array"


def _params(document: Mapping[str, Any], operation: Mapping[str, Any]) -> list[dict]:
    return [_resolve(document, p) for p in operation.get("parameters", [])]


def scoped_operations(document: Mapping[str, Any]) -> list[ScopedOperation]:
    """Every GET operation of the contract that the cross-project check applies to, sorted."""
    found: list[ScopedOperation] = []
    for path, item in document["paths"].items():
        operation = item.get("get")
        if operation is None:
            continue
        operation_id = operation["operationId"]
        params = _params(document, operation)
        query_names = {p["name"] for p in params if p.get("in") == "query"}
        path_names = {p["name"] for p in params if p.get("in") == "path"}
        scoped = [name for name in PROJECT_PARAMS if name in query_names]
        if scoped:
            found.append(ScopedOperation(operation_id, "GET", path, "query", scoped[0]))
        elif "project_id" in path_names:
            found.append(ScopedOperation(operation_id, "GET", path, "path", "project_id"))
        elif not path_names and _is_list(document, _ok_schema(document, operation)):
            found.append(ScopedOperation(operation_id, "GET", path, "item", None))
    return sorted(found, key=lambda op: (op.path, op.operation_id))


def _counter_prefixes(document: Mapping[str, Any]) -> dict[str, str]:
    """Maps each `<prefix>/counters` path to its listing path `<prefix>` when both exist."""
    paths = document["paths"]
    mapping = {}
    for path in paths:
        if path.endswith("/counters"):
            prefix = path[: -len("/counters")]
            if prefix in paths and paths[prefix].get("get") is not None:
                mapping[path] = prefix
    return mapping


def _fill(path: str, values: Mapping[str, str]) -> str:
    for name, value in values.items():
        path = path.replace("{" + name + "}", value)
    return path


def _get(client: Client, path: str, query: Mapping[str, str] | None = None):
    if query:
        path = f"{path}?{urlencode(query)}"
    return client.call("GET", path)


def _next_cursor(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    for key in ("next_cursor",):
        if body.get(key):
            return body[key]
    for key in ("page_info", "page"):
        block = body.get(key)
        if isinstance(block, dict) and block.get("next_cursor"):
            return block["next_cursor"]
    return None


def _all_items(client: Client, path: str, query: Mapping[str, str] | None = None):
    """Every item of a list, across pages. None when the caller is refused the listing."""
    items: list[Any] = []
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        q = dict(query or {})
        if cursor:
            q["cursor"] = cursor
        status, body = _get(client, path, q)
        if status != 200:
            # A refusal of the first page is a refused listing. A refusal after a page was read
            # is not: returning what was read would hide the rest of the list from the leak check.
            if cursor is None:
                return None
            raise AssertionError(
                f"GET {path} answered {status} on a later page: the walk is partial"
            )
        items.extend(body.get("items", []))
        cursor = _next_cursor(body)
        if not cursor:
            return items
    raise AssertionError(f"GET {path} has more than {MAX_PAGES} pages; the walk cannot finish")


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def _project_ids_in(value: Any) -> set[str]:
    return {match for text in _strings(value) for match in PROJECT_ID.findall(text)}


@pytest.fixture(scope="module")
def stack():
    stack_file = STATE_DIR / STACK_FILE
    principals_file = STATE_DIR / PRINCIPALS_FILE
    if not stack_file.is_file() or not principals_file.is_file():
        pytest.skip(
            f"AS-ID-02 / AS-CHT-04 wait on the stack (T522): {stack_file} or {principals_file} "
            "is absent. Q401's seed writes both."
        )
    origin = origin_of(json.loads(stack_file.read_text(encoding="utf-8")))
    principals = json.loads(principals_file.read_text(encoding="utf-8"))
    return origin, principals


def _client(stack_pair, key: str) -> Client:
    origin, principals = stack_pair
    if key not in principals:
        pytest.skip(f"principals.json has no persona {key!r}: the seed roster changed")
    return Client(base_url=origin, bearer=principals[key]["token"])


def _own_project_ids(client: Client) -> set[str]:
    items = _all_items(client, "/projects") or []
    return {item["id"] for item in items if isinstance(item.get("id"), str)}


@pytest.fixture(scope="module")
def contract(tmp_path_factory):
    output = tmp_path_factory.mktemp("bundles") / "control-plane.yaml"
    bundle(root_for("control-plane"), output)
    return yaml.safe_load(output.read_text(encoding="utf-8"))


def _leaks_of(
    client: Client,
    foreign: set[str],
    operation: ScopedOperation,
    project_id: str,
) -> list[str]:
    """The leaks one operation shows to `client` when asked about the foreign project."""
    if operation.kind == "query":
        # A query-kind operation always names its parameter: the invariant the parser enforces.
        assert operation.param is not None
        query = {operation.param: project_id}
        status, body = _get(client, operation.path, query)
        if status != 200:
            return []
        if isinstance(body, dict) and isinstance(body.get("items"), list):
            items = _all_items(client, operation.path, query) or []
            if items:
                return [f"{operation.operation_id}?{operation.param}=foreign: {len(items)} item(s)"]
            return []
        if _project_ids_in(body) & foreign:
            return [f"{operation.operation_id}?{operation.param}=foreign: body names foreign"]
        return []
    # kind == "path"
    status, body = _get(client, _fill(operation.path, {"project_id": project_id}))
    if status != 200:
        return []
    if _project_ids_in(body) & foreign or (isinstance(body, dict) and body.get("items")):
        return [f"{operation.operation_id} for a foreign project answered 200 with its data"]
    return []


def test_as_id_02(stack, contract):  # clause: AS-ID-02
    """AS-ID-02 (NFR-P7-07): each caller sees no foreign project's items, and every counter counts
    only the caller's items. The operations are generated from the contract."""
    operations = scoped_operations(contract)
    covered = {op.operation_id for op in operations}
    absent = [name for name in MUST_COVER if name not in covered]
    assert not absent, f"the generator found no operation for {absent}: the walk is broken"
    problems: list[str] = []
    for caller_key, foreign_key in PAIRS:
        caller = _client(stack, caller_key)
        foreign_client = _client(stack, foreign_key)
        own = _own_project_ids(caller)
        foreign = _own_project_ids(foreign_client) - own
        assert own and foreign, f"{caller_key} or {foreign_key} has no project of their own"
        # Every foreign project is probed, not one of them: a leak from the second is a leak.
        for operation in operations:
            if operation.kind == "item":
                listing = _all_items(caller, operation.path)
                if listing is not None:
                    leaked = [i for i in listing if _project_ids_in(i) & foreign]
                    if leaked:
                        problems.append(
                            f"{caller_key} sees {len(leaked)} foreign item(s) in "
                            f"{operation.operation_id}"
                        )
                continue
            for probe_project in sorted(foreign):
                problems.extend(
                    f"{caller_key}: {leak}"
                    for leak in _leaks_of(caller, foreign, operation, probe_project)
                )
        for counters_path, prefix in _counter_prefixes(contract).items():
            status, counts = _get(caller, counters_path)
            listing = _all_items(caller, prefix)
            if status == 200 and listing is not None:
                # The counters answer carries `all` (RunCounters requires it): its absence is a
                # broken answer, not a count of zero.
                assert "all" in counts, f"{counters_path} answered without `all`: {counts!r}"
                if counts["all"] != len(listing):
                    problems.append(
                        f"{caller_key}: {counters_path} counts {counts['all']} but the listing "
                        f"at {prefix} holds {len(listing)} of the caller's own"
                    )
            for probe_project in sorted(foreign):
                foreign_status, foreign_counts = _get(
                    caller, counters_path, {PROJECT_PARAMS[0]: probe_project}
                )
                if foreign_status == 200 and foreign_counts.get("all", 0) != 0:
                    problems.append(
                        f"{caller_key}: {counters_path} counts {foreign_counts['all']} for a "
                        "foreign project"
                    )
    assert not problems, "\n".join(problems)


def _project_id_named(client: Client, name: str) -> str:
    """The id of the caller's own project with this name, from the caller's own listing."""
    items = _all_items(client, "/projects") or []
    for item in items:
        if item.get("name") == name and isinstance(item.get("id"), str):
            return item["id"]
    pytest.skip(f"T522: the caller's own listing has no project named {name!r}")


def test_as_cht_04(stack, contract):  # clause: AS-CHT-04
    """AS-CHT-04: a "Only people here" thread is absent from a project member's list and read,
    and from their counters and search. Tess creates it in Billing and sets it to participants
    only (the create body has no visibility; the update does); Dana is a Billing developer who is
    not a participant."""
    owner = _client(stack, "tess")
    member = _client(stack, "dana")
    billing = _project_id_named(owner, "Billing")
    status, created = owner.call(
        "POST",
        "/chat/threads",
        {"project_id": billing, "text": "QA-4 private thread", "title": "QA-4 private"},
        key=f"qa-cht-04-create-{uuid.uuid4().hex}",
    )
    assert status in (200, 201), f"Tess could not create a thread: {status} {created!r}"
    thread = created.get("thread") if isinstance(created, dict) else None
    thread_id = thread.get("id") if isinstance(thread, dict) else None
    assert isinstance(thread_id, str), f"the created thread names no id: {created!r}"
    status, updated = owner.call(
        "PATCH",
        f"/chat/threads/{thread_id}",
        {"visibility": "participants_only"},
        key=f"qa-cht-04-visibility-{uuid.uuid4().hex}",
    )
    assert status == 200, f"Tess could not set the thread to participants only: {status}"
    assert updated.get("visibility") == "participants_only", (
        f"the thread is {updated.get('visibility')!r} after the update, not participants_only"
    )
    # The list must answer for Dana: a refused listing would make "absent" true by accident.
    listed = _all_items(member, "/chat/threads", {"project_id": billing})
    assert listed is not None, "Dana's chat list is refused: AS-CHT-04's list leg cannot run"
    assert thread_id not in {t.get("id") for t in listed}, (
        "a non-participant's chat list shows an Only-people-here thread"
    )
    read_status, _ = _get(member, f"/chat/threads/{thread_id}")
    assert read_status in REFUSALS, (
        f"a non-participant reads an Only-people-here thread: {read_status}"
    )
    counter_paths = [p for p in _counter_prefixes(contract) if "chat" in p]
    assert not counter_paths, "chat counters exist now: add their check to AS-CHT-04"
    chat_search = [p for p in contract["paths"] if "search" in p and "chat" in p]
    if not chat_search:
        pytest.skip(
            "AS-CHT-04's search leg waits for a chat search operation: the control-plane "
            "contract has none. The list and read legs above passed."
        )
    pytest.fail(
        f"the contract now has a chat search operation ({chat_search}): AS-CHT-04's search leg "
        "is not authored yet"
    )
