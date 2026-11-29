"""Validate the contract's example files against the contract (R-05).

Examples live in ``api/examples/<plane>/<domain>/<operationId>.<case>.yaml``
(see ``api/examples/README.md``). The contract is a *bundled* plane document:
one file whose ``$ref`` s are all internal ``#/…`` pointers, as
``scripts/contracts/bundle.py`` produces. This module checks the two against
each other:

- every example file names a real operation and resolves to one of its
  declared responses, and its ``value`` validates against that response's
  JSON schema — ``application/json``, or a ``+json`` type such as the
  ``application/problem+json`` every Kroker error uses (OpenAPI 3.1 schemas
  are JSON Schema 2020-12; ``format`` is an annotation and is not asserted);
- an example's ``headers`` (a mapping of names to string values) names the
  response's declared headers without regard to case; a declared header is
  checked against its Header Object's schema when it has one, an undeclared
  one is admitted unchecked, and an example of a response without content
  carries every header that response declares;
- no other top-level key is admitted than ``summary``, ``description``,
  ``value``, ``headers``, ``x-kroker-scenario`` and ``x-`` extensions;
- every declared response that has content has at least one example.

Which response an example belongs to is decided by its case
(:func:`resolve_status`), never by what its value happens to match — so the
mocks and the stub server, which need the status too, use the same rule.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from scripts.contracts.bundle import PLANES, REPO_ROOT, BundleError, bundle, output_for, root_for

EXAMPLES_ROOT = REPO_ROOT / "api" / "examples"
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
EXAMPLE_SUFFIXES = frozenset({".yaml", ".yml"})
MAX_ERRORS_PER_EXAMPLE = 5
MAX_REF_HOPS = 50
EXAMPLE_KEYS = frozenset({"summary", "description", "value", "headers", "x-kroker-scenario"})
DOCUMENT_URI = "urn:kroker:bundled-document"
STATUS_LIKE = re.compile(r"\d{3}|[1-5]xx|default")
LAYOUT = "<domain>/<operationId>.<case>.yaml"


class ExampleError(ValueError):
    """One example file cannot be used (see the message for why)."""


class _Unresolved(Exception):
    """A response cannot be reached inside the document."""

    def __init__(self, what: str) -> None:
        super().__init__(what)
        self.what = what


@dataclass(frozen=True)
class Example:
    """One example file: where it is and the names parsed from it."""

    path: Path
    operation_id: str
    case: str


@dataclass(frozen=True)
class Finding:
    """A problem. ``path`` is the example file, or None when the problem is
    the document's (a declared response) rather than a file's."""

    path: Path | None
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}" if self.path is not None else self.message


@dataclass(frozen=True)
class _Operation:
    operation_id: str
    path: str
    method: str
    node: Mapping[str, Any]


def split_example_name(stem: str) -> tuple[str, str] | None:
    """Split ``<operationId>.<case>`` on the first dot; None if either is empty."""
    operation_id, separator, case = stem.partition(".")
    if not separator or not operation_id or not case:
        return None
    return operation_id, case


def example_files(directory: Path) -> list[Path]:
    """Every example file (``*.yaml`` / ``*.yml``) under ``directory``, in
    path order, whatever its depth. A directory that does not exist is empty."""
    directory = Path(directory)
    return sorted(
        (
            path
            for path in directory.rglob("*")
            if path.is_file() and path.suffix in EXAMPLE_SUFFIXES
        ),
        key=str,
    )


def load_examples(directory: Path) -> tuple[list[Example], list[Finding]]:
    """Read every example under ``directory`` (a plane's examples directory).

    Returns the examples in path order, plus one finding for each YAML file
    that does not sit at ``<domain>/<operationId>.<case>.yaml``. A directory
    that does not exist is an empty set.
    """
    directory = Path(directory)
    examples: list[Example] = []
    findings: list[Finding] = []
    for path in example_files(directory):
        parts = path.relative_to(directory).parts
        name = split_example_name(path.stem) if len(parts) == 2 else None
        if name is None:
            findings.append(Finding(path, f"not an example file name: expected {LAYOUT}"))
            continue
        examples.append(Example(path, *name))
    return examples, findings


def read_yaml(path: Path) -> Any:
    """What a YAML file holds; raises :class:`ExampleError` when it cannot
    be read."""
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError, OSError) as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        raise ExampleError(f"cannot be read as YAML: {reason}") from error


def read_value(example: Example) -> Any:
    """The ``value`` of an example file; raises :class:`ExampleError`."""
    loaded = read_yaml(example.path)
    if not isinstance(loaded, Mapping) or "value" not in loaded:
        raise ExampleError("not an Example Object: expected a mapping with an inline value")
    return loaded["value"]


def read_headers(example: Example) -> dict[str, str]:
    """The ``headers`` of an example file, a mapping of names to string values
    (``{}`` when it carries none); raises :class:`ExampleError`."""
    loaded = read_yaml(example.path)
    if not isinstance(loaded, Mapping) or "headers" not in loaded:
        return {}
    headers = loaded["headers"]
    if not isinstance(headers, Mapping):
        raise ExampleError("headers is not a mapping of header names to string values")
    for name, value in headers.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise ExampleError(f"header {name!r} is not a string value")
    return dict(headers)


def _declared(operation: Mapping[str, Any]) -> list[str]:
    responses = operation.get("responses")
    return [str(key) for key in responses] if isinstance(responses, Mapping) else []


def _is_success(key: str) -> bool:
    return key.isdigit() and 200 <= int(key) < 300


def _is_redirect(key: str) -> bool:
    return key.isdigit() and 300 <= int(key) < 400


def resolve_status(case: str, operation: Mapping[str, Any]) -> str:
    """The declared response (a key of ``operation["responses"]``) a case names.

    The trailing token of each dot-separated segment of the case (the text
    after the last ``-`` or ``_``) that looks like a response — three digits,
    ``[1-5]xx`` or ``default`` — names one, compared case-insensitively with
    the declared keys. Naming an undeclared response is an error: the example
    or the contract is wrong. A case naming none belongs to the operation's
    single 2xx response — or, for an operation that declares no 2xx, to its
    single 3xx response (a redirecting operation's ``ok`` is its redirect).
    """
    declared = _declared(operation)
    named: list[str] = []
    for segment in case.split("."):
        token = re.split(r"[-_]", segment)[-1]
        if not STATUS_LIKE.fullmatch(token.lower()):
            continue
        match = next((key for key in declared if key.lower() == token.lower()), None)
        if match is None:
            raise ExampleError(
                f"operation declares no {token} response (declared: {', '.join(declared)})"
            )
        named.append(match)
    if len(named) > 1:
        raise ExampleError(f"case names more than one response: {', '.join(named)}")
    if named:
        return named[0]
    success = [key for key in declared if _is_success(key)]
    if not success:
        redirects = [key for key in declared if _is_redirect(key)]
        if len(redirects) == 1:
            return redirects[0]
    if len(success) != 1:
        raise ExampleError(
            "case names no response and the operation has not exactly one 2xx response "
            f"(declared: {', '.join(declared)})"
        )
    return success[0]


def iter_operations(document: Mapping[str, Any]) -> Iterator[_Operation]:
    """Every operation of a (bundled) document, in document order."""
    if not isinstance(document, Mapping):
        return
    paths = document.get("paths")
    if not isinstance(paths, Mapping):
        return
    for path, item in paths.items():
        if not isinstance(item, Mapping):
            continue
        for method in METHODS:
            operation = item.get(method)
            if isinstance(operation, Mapping) and isinstance(operation.get("operationId"), str):
                yield _Operation(operation["operationId"], str(path), method, operation)


def _escape(token: str) -> str:
    return str(token).replace("~", "~0").replace("/", "~1")


def _at(document: Mapping[str, Any], pointer: str) -> Any:
    node: Any = document
    for part in pointer.split("/")[1:]:
        try:
            node = node[part.replace("~1", "/").replace("~0", "~")]
        except (KeyError, TypeError, IndexError) as error:
            raise _Unresolved(pointer) from error
    return node


def _deref(document: Mapping[str, Any], pointer: str) -> tuple[Any, str]:
    """The node at ``pointer``, following internal ``#/…`` references; with
    the pointer it was finally found at."""
    node = _at(document, pointer)
    for _ in range(MAX_REF_HOPS):
        if not (isinstance(node, Mapping) and "$ref" in node):
            return node, pointer
        ref = node["$ref"]
        if not (isinstance(ref, str) and ref.startswith("#/")):
            raise _Unresolved(str(ref))
        pointer = ref[1:]
        node = _at(document, pointer)
    raise _Unresolved("reference chain too long")


def _resolve_response(
    document: Mapping[str, Any], operation: _Operation, key: str
) -> tuple[Any, str]:
    """The response object for a declared key and the pointer it was found at."""
    return _deref(
        document, f"/paths/{_escape(operation.path)}/{operation.method}/responses/{_escape(key)}"
    )


def _content(response: Any) -> Mapping[str, Any] | None:
    content = response.get("content") if isinstance(response, Mapping) else None
    return content if isinstance(content, Mapping) and content else None


def _is_json(media_type: object) -> bool:
    """`application/json`, or a structured-syntax `+json` type such as the
    RFC 9457 `application/problem+json` every Kroker error uses (RFC 6839)."""
    if not isinstance(media_type, str):
        return False
    media_type = media_type.lower()
    return media_type == "application/json" or media_type.endswith("+json")


def _json_media_types(content: Mapping[str, Any]) -> list[str]:
    """The JSON media types a response offers, the one an example is checked
    against first: `application/json` if present, else the first `+json` type
    in content order."""
    keys = [str(key) for key in content if _is_json(key)]
    return sorted(keys, key=lambda key: key.lower() != "application/json")


def _schema_pointer(content: Mapping[str, Any], pointer: str) -> str | None:
    """Where the selected JSON media type's schema lives, if it declares one.

    The caller has established that the response offers a JSON media type.
    """
    media_type = _json_media_types(content)[0]
    media = content[media_type]
    if isinstance(media, Mapping) and "schema" in media:
        return f"{pointer}/content/{_escape(media_type)}/schema"
    return None


def _schemaless(content: Mapping[str, Any]) -> list[str]:
    """The JSON media types of a response that declare no schema."""
    schemaless = []
    for media_type in _json_media_types(content):
        media = content[media_type]
        if not (isinstance(media, Mapping) and "schema" in media):
            schemaless.append(media_type)
    return schemaless


def _validator(document: Mapping[str, Any], pointer: str) -> Draft202012Validator:
    """A validator for the subschema at ``pointer`` of the bundled document.

    The validator is pointed at the subschema by an absolute reference into
    the document registered as a resource, so the subschema's own ``#/…``
    refs resolve against the document root. (Validating the subschema on its
    own cannot resolve them.)
    """
    resource = Resource.from_contents(document, default_specification=DRAFT202012)
    registry = Registry().with_resource(uri=DOCUMENT_URI, resource=resource)
    return Draft202012Validator({"$ref": DOCUMENT_URI + "#" + pointer}, registry=registry)


def _describe(error: ValidationError) -> str:
    text = f"{error.json_path}: {error.message}"
    context = getattr(error, "context", None)
    if context:
        text += (
            " (" + "; ".join(f"{inner.json_path}: {inner.message}" for inner in context[:3]) + ")"
        )
    return text


def _check_value(
    document: Mapping[str, Any],
    operation: _Operation,
    example: Example,
    key: str,
    value: Any,
) -> list[Finding]:
    """Findings about one example's value, given the response it belongs to."""
    try:
        response, pointer = _resolve_response(document, operation, key)
    except _Unresolved:
        return []  # the document pass reports it
    content = _content(response)
    if content is None:
        if value is None:
            return []
        return [Finding(example.path, f"response {key} has no body: value must be null")]
    media_types = _json_media_types(content)
    if not media_types:
        return []  # no JSON body: there is no schema to check against
    schema_pointer = _schema_pointer(content, pointer)
    if schema_pointer is None:
        return []  # the document pass reports the missing schema
    try:
        validator = _validator(document, schema_pointer)
        errors = sorted(validator.iter_errors(value), key=lambda error: str(error.json_path))
    except Exception as error:
        return [Finding(example.path, f"the {key} response schema cannot be used: {error!r}")]
    return [
        Finding(example.path, f"value is not a valid {key} response: {_describe(error)}")
        for error in errors[:MAX_ERRORS_PER_EXAMPLE]
    ]


def _check_keys(example: Example) -> list[Finding]:
    """Findings about an example file's top-level keys: one for each key that
    is not one of :data:`EXAMPLE_KEYS` or an ``x-`` extension, naming it."""
    loaded = read_yaml(example.path)
    if not isinstance(loaded, Mapping):
        return []  # read_value reports it
    return [
        Finding(
            example.path,
            f"unknown key {key!r}: an example holds summary, description, value, headers "
            "and x- extensions alone",
        )
        for key in loaded
        if not (isinstance(key, str) and (key in EXAMPLE_KEYS or key.startswith("x-")))
    ]


def _check_headers(
    document: Mapping[str, Any],
    operation: _Operation,
    example: Example,
    key: str,
    headers: Mapping[str, str],
) -> list[Finding]:
    """Findings about one example's headers, given the response they belong to.

    Names are matched without regard to case. A declared header is checked
    against its Header Object's schema when it has one; an undeclared one is
    admitted unchecked. An example of a response without content carries every
    header that response declares — with content, headers are never required.
    """
    try:
        response, pointer = _resolve_response(document, operation, key)
    except _Unresolved:
        return []  # the document pass reports it
    declared = response.get("headers") if isinstance(response, Mapping) else None
    if not isinstance(declared, Mapping):
        return []
    carried = {name.lower(): name for name in headers}
    body_less = _content(response) is None
    findings: list[Finding] = []
    for name, header in declared.items():
        present = carried.get(str(name).lower())
        if present is None:
            if body_less:
                findings.append(
                    Finding(
                        example.path,
                        f"response {key} declares header {name}, which the example does not carry",
                    )
                )
            continue
        if not (isinstance(header, Mapping) and isinstance(header.get("schema"), Mapping)):
            continue  # described only: there is no schema to check against
        try:
            validator = _validator(document, f"{pointer}/headers/{_escape(name)}/schema")
            errors = sorted(
                validator.iter_errors(headers[present]), key=lambda error: str(error.json_path)
            )
        except Exception as error:
            return [
                Finding(
                    example.path,
                    f"the {key} response's header {name} schema cannot be used: {error!r}",
                )
            ]
        findings.extend(
            Finding(
                example.path, f"header {name} is not valid for response {key}: {_describe(error)}"
            )
            for error in errors[:MAX_ERRORS_PER_EXAMPLE]
        )
    return findings


def _check_document(
    document: Mapping[str, Any],
    operations: Mapping[str, _Operation],
    covered: set[tuple[str, str]],
) -> list[Finding]:
    """Document findings, in document order: unbundled responses, responses
    without a schema, and declared responses no example covers."""
    findings: list[Finding] = []
    for operation_id, operation in operations.items():
        for key in _declared(operation.node):
            try:
                response, pointer = _resolve_response(document, operation, key)
            except _Unresolved as error:
                findings.append(
                    Finding(None, f"{operation_id}: response {key} is not bundled: {error.what}")
                )
                continue
            content = _content(response)
            if content is None:
                continue  # nothing to exemplify (a 204)
            for media_type in _schemaless(content):
                findings.append(
                    Finding(
                        None,
                        f"{operation_id}: response {key} declares {media_type} without a schema",
                    )
                )
            if (operation_id, key) not in covered:
                suggested = "ok" if _is_success(key) else f"problem-{key}"
                findings.append(
                    Finding(
                        None,
                        f"{operation_id}: response {key} has no example (case e.g. {suggested})",
                    )
                )
    return findings


def validate_examples(document: Mapping[str, Any], directory: Path) -> list[Finding]:
    """Check a bundled document against an examples directory; [] when clean.

    Never raises on bad content: every problem is a :class:`Finding`. Files
    are reported in path order, then the document. A file whose status
    resolves counts as its response's example even when its content is
    wrong — that defect is reported on the file, once.
    """
    findings: list[Finding] = []
    examples, layout = load_examples(Path(directory))
    findings.extend(layout)
    operations = {operation.operation_id: operation for operation in iter_operations(document)}
    covered: set[tuple[str, str]] = set()
    seen: dict[tuple[str, str], Example] = {}
    for example in examples:
        operation = operations.get(example.operation_id)
        if operation is None:
            findings.append(
                Finding(example.path, f"operationId {example.operation_id} is not in the document")
            )
            continue
        identity = (example.operation_id, example.case)
        if identity in seen:
            findings.append(
                Finding(
                    example.path,
                    f"duplicate of {seen[identity].path}: the same operation and case",
                )
            )
            continue
        seen[identity] = example
        try:
            key = resolve_status(example.case, operation.node)
        except ExampleError as error:
            findings.append(Finding(example.path, str(error)))
            continue
        covered.add((example.operation_id, key))
        try:
            value = read_value(example)
        except ExampleError as error:
            findings.append(Finding(example.path, str(error)))
            continue
        findings.extend(_check_keys(example))
        try:
            headers = read_headers(example)
        except ExampleError as error:
            findings.append(Finding(example.path, str(error)))
            continue
        findings.extend(_check_headers(document, operation, example, key, headers))
        findings.extend(_check_value(document, operation, example, key, value))
    findings.extend(_check_document(document, operations, covered))
    return findings


def main(argv: list[str] | None = None) -> int:
    """Bundle and validate the named planes (all three by default); 0 when clean."""
    status = 0
    for plane in list(argv) if argv else list(PLANES):
        try:
            document = yaml.safe_load(bundle(root_for(plane), output_for(plane)).read_text())
        except BundleError as error:
            print(error)
            status = 1
            continue
        findings = validate_examples(document, EXAMPLES_ROOT / plane)
        for finding in findings:
            print(finding)
        if findings:
            status = 1
            continue
        examples, _ = load_examples(EXAMPLES_ROOT / plane)
        print(f"examples ok: {plane} ({len(examples)} examples)")
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
