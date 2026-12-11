"""The ingest gateway, the refusals: what the happy rows must not let pass (T067).

Complements `test_ingest.py` (the reader and H01 to H06) and `test_ingest_documents.py` (H07 to
H12). This file pins C01 to C12 of Part D of `.workspace/tmp/2026-12-11-p7-T067-contract.md`,
written by qa-chaos. Each row copies what the happy rows read under `tmp_path` (the ingest root,
its schemas and examples, the control plane's documents, the inventory's directory and the oracle),
points the two happy modules and `engine_drift` at that copy, first shows that the happy rows it
names pass, then puts its claim on the copy and requires those rows to fail, each for the reason
named. A row of several breaks puts each alone on the restored copy, then all together. A change is
written only into the copy's ingest documents or ingest examples. The tree holds no ingest
operation today: at RED the named rows fail on the copy as it stands, and no stand-in is written.
The tree's files are only read.

The reason is read from the list the failing row compares with the empty one: pytest cuts the
assertion's own message short.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts import engine_drift
from tests.contracts import test_data_plane as plane
from tests.contracts import test_ingest as reader
from tests.contracts import test_ingest_documents as documents
from tests.contracts.test_ingest import _locate_safe, operations
from tests.contracts.test_ingest import (
    test_h01_the_root_holds_twelve_inline_items_equal_to_the_inventory as h01,
)
from tests.contracts.test_ingest import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_ingest import (
    test_h03_all_twelve_declare_dataplane_ingest_and_no_other as h03,
)
from tests.contracts.test_ingest import (
    test_h04_every_operation_documents_its_problem_responses as h04,
)
from tests.contracts.test_ingest import (
    test_h05_the_engine_pairs_are_equal_and_the_wrapper_is_declared as h05,
)
from tests.contracts.test_ingest import (
    test_h06_no_class_a_free_text_is_classed_and_enums_are_open as h06,
)
from tests.contracts.test_ingest_documents import (
    test_h07_the_response_sets_are_the_d8_table as h07,
)
from tests.contracts.test_ingest_documents import (
    test_h08_each_domain_mints_its_problem_schemas_and_they_register as h08,
)
from tests.contracts.test_ingest_documents import (
    test_h09_the_entities_carry_their_members_and_their_refs as h09,
)
from tests.contracts.test_ingest_documents import (
    test_h10_the_examples_are_referenced_named_valid_and_one_per_code as h10,
)
from tests.contracts.test_ingest_documents import (
    test_h11_each_scenario_is_tagged_where_the_contract_places_it as h11,
)
from tests.contracts.test_ingest_documents import (
    test_h12_the_examples_hold_the_contracts_own_words as h12,
)

Row = Callable[[], object]
# A break: its claim, how it is put, and for each row that must catch it the words of its failure.
Part = tuple[str, Callable[[], None], dict[str, str]]
Spot = tuple[Path, tuple[str, ...]]

SCENARIO = "x-kroker-scenario"
CONTENT_CLASS = "x-kroker-content-class"
REVOKED = "lookups_getAgentSession.revoked-200"
EXTERNAL = "paths/hints.yaml"
BATCH = "HintsBatch"

# What the happy rows read: the directories, when the tree holds them, and the oracle.
TREES = (
    "api/ingest",
    "api/examples/ingest",
    "api/control-plane",
    ".specify/specs/027-p7-console",
)
ORACLE = "api/permissions.yaml"
CONSTANTS = ("ROOT", "INGEST", "OPENAPI", "CORE", "PERMISSIONS", "INVENTORY")
MAPPED = ("SCHEMAS_DIRS", "EXAMPLES_DIRS")


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point the modules at the copy. A directory the
    tree does not hold is not made: no stand-in. Both happy modules bind the path constants by name,
    so each is set on each. `_rel` names files from the data plane reader's `ROOT`. The engine's
    comparison reads its two documents, and what they `$ref`, from its own `ROOT`."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        if (tree / name).is_dir():
            shutil.copytree(tree / name, root / name)
    (root / ORACLE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tree / ORACLE, root / ORACLE)

    def there(path: Path) -> Path:
        return root / path.relative_to(tree)

    for module in (reader, documents):
        for name in CONSTANTS:
            if hasattr(module, name):
                monkeypatch.setattr(module, name, there(getattr(module, name)))
        for name in MAPPED:
            moved = {tag: there(path) for tag, path in getattr(module, name).items()}
            monkeypatch.setattr(module, name, moved)
    monkeypatch.setattr(plane, "ROOT", root)
    monkeypatch.setattr(engine_drift, "ROOT", root)


def _homes() -> tuple[Path, Path]:
    """The two directories of the copy a break may write: the ingest documents and examples."""
    return reader.INGEST, reader.ROOT / "api" / "examples" / "ingest"


def _held() -> dict[Path, bytes]:
    return {file: file.read_bytes() for home in _homes() for file in home.rglob("*.yaml")}


def _restore(held: dict[Path, bytes]) -> None:
    """Every held file as it was, and no file a break added."""
    for home in _homes():
        for file in home.rglob("*.yaml"):
            if file not in held:
                file.unlink()
    for file, content in held.items():
        file.write_bytes(content)


def _refused(name: str, row: Row, claim: str, reason: str) -> None:
    """The happy row must now fail, and one of its failures must hold `reason`."""
    with pytest.raises(AssertionError) as caught:
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")
    found = caught.traceback[-1].frame.f_locals.get("failures")
    assert isinstance(found, list), f"claim: {name} stopped without a list of failures: {found!r}"
    assert any(reason in str(item) for item in found), (
        f"claim: {name} fails where {claim}, but not for {reason!r}: {found}"
    )


def _claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: tuple[Part, ...], **rows: Row
) -> None:
    """The shape of every row: the copy; each named row passing on it (the premise); each break
    alone on the restored copy, its rows failing for their reasons; then, of several breaks, all
    together, every reason still found."""
    _room(tmp_path, monkeypatch)
    for row in rows.values():
        row()
    held = _held()
    for claim, apply, reasons in parts:
        apply()
        for name, reason in reasons.items():
            _refused(name, rows[name], claim, reason)
        _restore(held)
    if len(parts) == 1:
        return
    for _, apply, _ in parts:
        apply()
    for claim, _, reasons in parts:
        for name, reason in reasons.items():
            _refused(name, rows[name], f"{claim}, with the row's other breaks", reason)


def _load(file: Path) -> Any:
    return yaml.safe_load(file.read_text(encoding="utf-8"))


def _write(file: Path, document: Any) -> None:
    """Write a document, and only into the copy's ingest documents or ingest examples."""
    ours = any(file.resolve().is_relative_to(home.resolve()) for home in _homes())
    assert ours, f"claim: {file} is not ours"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), "utf-8")


def _spot(file: Path, *keys: str) -> Spot:
    """Where `keys` lead from `file`, every `$ref` on the way and at the end followed."""
    node: Any = _load(file)
    trail: list[str] = []
    pending = list(keys)
    while True:
        while isinstance(node, dict) and "$ref" in node:
            node, file, pointer = _locate_safe(node["$ref"], file)
            parts = [part for part in pointer.split("/") if part]
            trail = [part.replace("~1", "/").replace("~0", "~") for part in parts]
        if not pending:
            return file, tuple(trail)
        key = pending.pop(0)
        assert key in node, f"claim: {file.name} holds nothing under {key!r} at {trail}"
        node = node[key]
        trail.append(key)


@contextmanager
def _edit(file: Path, *keys: str) -> Iterator[Any]:
    """The node `keys` lead to, `$ref`s followed; what the body does to it is written back."""
    where, trail = _spot(file, *keys)
    document = _load(where)
    node: Any = document
    for key in trail:
        node = node[key]
    yield node
    _write(where, document)


def _where(oid: str) -> tuple[str, str]:
    """The path and the method under which the operation `oid` stands in the root."""
    found = [(route, method) for method, route, op, _ in operations() if op["operationId"] == oid]
    assert len(found) == 1, f"claim: {oid} stands {len(found)} times on the copy"
    route, method = found[0]
    return route, method.lower()


@contextmanager
def _operation(oid: str) -> Iterator[dict[str, Any]]:
    with _edit(reader.OPENAPI, "paths", *_where(oid)) as node:
        yield node


def _mark(oid: str, key: str, value: Any) -> None:
    with _operation(oid) as node:
        assert node.get(key) != value, f"claim: {oid} already holds {key}: {value}"
        node[key] = value


def _unanswered(oid: str, status: str) -> None:
    with _operation(oid) as node:
        key = next((held for held in node["responses"] if str(held) == status), None)
        assert key is not None, f"claim: {oid} documents no {status} to remove"
        del node["responses"][key]


@contextmanager
def _entity(tag: str, name: str) -> Iterator[dict[str, Any]]:
    """A schema in the copy, to change: under the file's own stem when that is its only key."""
    file = reader.SCHEMAS_DIRS[tag] / f"{name}.yaml"
    assert file.is_file(), f"claim: the schema {name} is absent"
    with _edit(file, *((name,) if list(_load(file)) == [name] else ())) as node:
        yield node


def _example(name: str) -> Path:
    file = reader.EXAMPLES_DIRS[name.split("_")[0]] / f"{name}.yaml"
    assert file.is_file(), f"claim: the example {file.name} is absent"
    return file


def _shown(name: str, key: str, value: Any) -> None:
    """Set `key` in the `value` of the example `name`."""
    with _edit(_example(name), "value") as shown:
        assert shown.get(key) != value, f"claim: {name} already shows {key}: {value!r}"
        shown[key] = value


def _removed_item() -> None:
    root = _load(reader.OPENAPI)
    assert root["paths"].pop("/proposals", None) is not None, "claim: no /proposals to remove"
    _write(reader.OPENAPI, root)


def _externalized_item() -> None:
    """The heartbeat's item moved to a path file of its own, the root holding a `$ref` to it."""
    root = _load(reader.OPENAPI)
    _write(reader.INGEST / EXTERNAL, {"/heartbeat": root["paths"]["/heartbeat"]})
    root["paths"]["/heartbeat"] = {"$ref": f"./{EXTERNAL}#/~1heartbeat"}
    _write(reader.OPENAPI, root)


def _classed_a() -> None:
    with _entity("published", "PublishedMessage") as schema:
        schema["properties"]["text"][CONTENT_CLASS] = "A"


def _unopened() -> None:
    with _entity("published", "PublishedMessage") as schema:
        found = schema["properties"]["kind"].pop("x-open-enum", None)
        assert isinstance(found, bool), "claim: the message's kind declares no x-open-enum"


def _referenced_wrapper() -> None:
    """The hints' inline body moved to a schema file, the operation holding a `$ref` to it."""
    keys = ("requestBody", "content", "application/json")
    with _operation("hints_postHints") as node:
        media = node[keys[0]][keys[1]][keys[2]]
        wrapper = media["schema"]
        assert "$ref" not in wrapper, "claim: the body is not inline to begin with"
        items = wrapper["properties"]["hints"]["items"]
        pointer = items["$ref"].partition("#")[2]
        items["$ref"] = f"{'../' * 4}control-plane/components/schemas/core/core.yaml#{pointer}"
        _write(reader.SCHEMAS_DIRS["hints"] / f"{BATCH}.yaml", {BATCH: wrapper})
        media["schema"] = {"$ref": f"./components/schemas/hints/{BATCH}.yaml#/{BATCH}"}


def _unbounded_wrapper() -> None:
    """`minItems: 1` dropped from the hints' batch, wherever the body stands."""
    path, method = _where("hints_postHints")
    keys = ("paths", path, method, "requestBody", "content", "application/json", "schema")
    with _edit(reader.OPENAPI, *keys, "properties", "hints") as hints:
        assert hints.pop("minItems", None) == 1, "claim: the batch declares no minItems: 1"


def _message_opened() -> None:
    with _entity("published", "PublishedMessage") as schema:
        assert schema["additionalProperties"] is False, "claim: the message is not closed"
        schema["additionalProperties"] = True


def _card_unclosed() -> None:
    with _entity("published", "ProposedCard") as schema:
        assert schema.pop("additionalProperties", None) is False, "claim: the card is not closed"


def _proposal_longer() -> None:
    with _entity("published", "PublishedProposal") as schema:
        why = schema["properties"]["why"]
        assert why["maxLength"] == 4000, "claim: why is not bounded at 4000"
        why["maxLength"] = 4001


def _secret_declares_value() -> None:
    with _entity("lookups", "SecretRefMetadata") as schema:
        assert "value" not in schema["properties"], "claim: it already declares a value"
        schema["properties"]["value"] = {"type": "string", CONTENT_CLASS: "D"}


def _hints_403_forbidden() -> None:
    with _entity("hints", "Problem403Forbidden") as schema:
        found = [
            member["properties"]["code"]
            for member in schema["allOf"]
            if "code" in member.get("properties", {})
        ]
        assert len(found) == 1, f"claim: {len(found)} members of the 403 spell a code"
        found[0].pop("enum", None)
        found[0]["const"] = "forbidden"


def _scenario_moved() -> None:
    """`AS-GW-03` taken off the revoked 200 and set on the session's `ok`."""
    with _edit(_example(REVOKED)) as revoked:
        assert revoked.pop(SCENARIO, None) == "AS-GW-03", "claim: the revoked 200 is not tagged"
    with _edit(_example("lookups_getAgentSession.ok")) as active:
        active[SCENARIO] = "AS-GW-03"


def _tagged(name: str, scenario: str) -> None:
    with _edit(_example(name)) as example:
        assert SCENARIO not in example, f"claim: {name} already names a scenario"
        example[SCENARIO] = scenario


def _dated(name: str, spelled: str) -> None:
    """Give the example a `description` written as a bare YAML date or timestamp."""
    file = _example(name)
    example = _load(file)
    example.pop("description", None)
    _write(file, example)
    file.write_text(file.read_text("utf-8") + f"description: {spelled}\n", "utf-8")


# C01 — a path item removed, `/proposals`; another externalized behind a `$ref`: H01 fails.
def test_c01_item_not_inline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gone = "published_postProposal POST /proposals is an inventory row"
    parts: tuple[Part, ...] = (
        ("the proposals' item is gone", _removed_item, {"H01": gone}),
        (
            "the heartbeat's item is a $ref",
            _externalized_item,
            {"H01": "/heartbeat is not an inline path item"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H01=h01)


# C02 — an operation under a wrong tag; an `operationId` out of shape: H02 fails.
def test_c02_tag_or_id_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "the audit write is tagged lookups",
            lambda: _mark("hints_postAudit", "tags", ["lookups"]),
            {"H02": "its tags are ['lookups']"},
        ),
        (
            "the run-as lookup is named lookups_runas",
            lambda: _mark("lookups_getRunAs", "operationId", "lookups_runas"),
            {"H02": "lookups_runas at /automations/{automation_id}/run-as: its operationId"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H02=h02)


# C03 — the permission swapped; `x-kroker-principal: person` added: H03 fails.
def test_c03_permission_or_principal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "the quota lookup holds audit.read",
            lambda: _mark("lookups_getQuotaSettings", "x-kroker-permission", "audit.read"),
            {"H03": "its permission is audit.read"},
        ),
        (
            "the audit write is person-only",
            lambda: _mark("hints_postAudit", "x-kroker-principal", "person"),
            {"H03": "hints_postAudit at /audit: it declares x-kroker-principal: person"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H03=h03)


# C04 — class A on an ingest schema; an enum without `x-open-enum`: H06 fails.
def test_c04_class_a_or_unopened_enum(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the message's text is class A", _classed_a, {"H06": "is class A"}),
        (
            "the message's kind declares no x-open-enum",
            _unopened,
            {"H06": "is an enum with no boolean x-open-enum"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H06=h06)


# C05 — the hints' inline batch behind a `$ref`; the batch without `minItems: 1`: H05 fails.
def test_c05_batch_wrapper_broken(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wrapper = "its body is not the inline {hints: [EventHint]} wrapper"
    parts: tuple[Part, ...] = (
        ("the hints' body is a $ref", _referenced_wrapper, {"H05": wrapper}),
        ("the hints' batch may be empty", _unbounded_wrapper, {"H05": wrapper}),
    )
    _claimed(tmp_path, monkeypatch, parts, H05=h05)


# C06 — a published body opened, one with its `additionalProperties` dropped, a text bound raised
# past 4000: H05 fails, by the engine's own line.
def test_c06_published_body_drifts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    line = "differs from api/ingest/openapi.yaml#published_post"
    parts: tuple[Part, ...] = (
        (
            "the message is open",
            _message_opened,
            {"H05": f"{line}Message at $.additionalProperties"},
        ),
        (
            "the card is not declared closed",
            _card_unclosed,
            {"H05": f"{line}Card at $.additionalProperties"},
        ),
        (
            "the proposal's why runs past 4000",
            _proposal_longer,
            {"H05": f"{line}Proposal at $.properties.why.maxLength"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H05=h05)


# C07 — `SecretRefMetadata` given a `value`: H09 fails. A `value` in the secret's `ok`: H12 fails.
def test_c07_secret_value_shown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "the secret's metadata declares a value",
            _secret_declares_value,
            {"H09": "is open or declares value"},
        ),
        (
            "the secret's ok shows a value",
            lambda: _shown("lookups_resolveSecretRef.ok", "value", "sk-ant-not-a-key"),
            {"H12": "lookups_resolveSecretRef.ok.yaml carries a value"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H09=h09, H12=h12)


# C08 — a lookup without its 404; a write without its 422: H04 and H07 fail on each.
def test_c08_response_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "the run-as lookup documents no 404",
            lambda: _unanswered("lookups_getRunAs", "404"),
            {"H04": "it documents no 404", "H07": "lookups_getRunAs: its responses are"},
        ),
        (
            "the heartbeat documents no 422",
            lambda: _unanswered("hints_postHeartbeat", "422"),
            {"H04": "it documents no 422", "H07": "hints_postHeartbeat: its responses are"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H04=h04, H07=h07)


# C09 — a 403 schema coding `forbidden`: H08 fails. A 403 example coding `forbidden`: H12 fails.
# `forbidden` is no code of the core's Problem, so the schema admits none.
def test_c09_forbidden_miscoded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "the hints' 403 schema codes forbidden",
            _hints_403_forbidden,
            {"H08": "hints/Problem403Forbidden.yaml admits [], expected code 403"},
        ),
        (
            "the run-as 403 example codes forbidden",
            lambda: _shown("lookups_getRunAs.forbidden-403", "code", "forbidden"),
            {"H12": "carries code 'forbidden', not not_in_mapped_role"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H08=h08, H12=h12)


# C10 — `AS-GW-03` moved off the revoked 200; `AS-EXIT1-01` tagged; `AS-HYB-05` tagged: H11 fails.
def test_c10_scenario_misplaced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "AS-GW-03 stands on the session's ok",
            _scenario_moved,
            {"H11": "is not tagged AS-GW-03"},
        ),
        (
            "the message's ok is tagged AS-EXIT1-01",
            lambda: _tagged("published_postMessage.ok", "AS-EXIT1-01"),
            {"H11": "names AS-EXIT1-01"},
        ),
        (
            "the hints' ok is tagged AS-HYB-05",
            lambda: _tagged("hints_postHints.ok", "AS-HYB-05"),
            {"H11": "names AS-HYB-05"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H11=h11)


# C11 — an unquoted date in one example, an unquoted timestamp in another: H10 fails.
def test_c11_unquoted_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bare = ".ok.yaml holds an unquoted date or timestamp"
    parts: tuple[Part, ...] = (
        (
            "an example holds a bare date",
            lambda: _dated("lookups_getRunAs.ok", "2026-12-11"),
            {"H10": f"lookups_getRunAs{bare}"},
        ),
        (
            "an example holds a bare timestamp",
            lambda: _dated("hints_postAudit.ok", "2026-12-11T09:30:00Z"),
            {"H10": f"hints_postAudit{bare}"},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H10=h10)


# C12 — the revoked 200 with its member active; with a permission left: H12 fails.
def test_c12_revoked_session_alive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lost = "does not show the lost membership"
    parts: tuple[Part, ...] = (
        (
            "the revoked session's person is active",
            lambda: _shown(REVOKED, "on_behalf_of_active", True),
            {"H12": lost},
        ),
        (
            "the revoked session keeps a permission",
            lambda: _shown(REVOKED, "current_permissions", ["project.read"]),
            {"H12": lost},
        ),
    )
    _claimed(tmp_path, monkeypatch, parts, H12=h12)
