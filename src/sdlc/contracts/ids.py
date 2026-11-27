"""The `dec_` codec: a decision's address, and the id that carries it (CR-02).

A decision id is an ADDRESS, ``dec_<w>.<k>``: ``<w>`` is the stable workflow id in base64url
without padding and ``<k>`` is the pending key verbatim. It is never the engine's per-attempt
run id, so continue-as-new does not break a chat card. It is not a secret: authorization is
checked on every call, and a forged id decodes to a well-formed address like any other.

The words are api/CONVENTIONS.md's ("A decision id"); the pattern is the control plane's
(``DecisionRef.id`` in api/control-plane/components/schemas/core/core.yaml).
"""

import base64
import dataclasses
import re

__all__ = [
    "DECISION_ID_PATTERN",
    "DecisionAddress",
    "PENDING_KEY_PATTERN",
    "PREFIX",
    "SEPARATOR",
    "decode_decision_id",
    "encode_decision_id",
]

PREFIX = "dec_"
SEPARATOR = "."
PENDING_KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
DECISION_ID_PATTERN = re.compile(r"^dec_[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
_WORKFLOW_PART_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


def _refused(message: str) -> ValueError:
    """A plain ValueError: never one of its subclasses (binascii's and Unicode's are)."""
    return ValueError(message)


def _text(value: object, name: str) -> str:
    """The value as text, or a plain TypeError: the codec's one answer to a non-string."""
    if not isinstance(value, str):
        raise TypeError(f"{name} must be str, not {type(value).__name__}")
    return value


def _check_workflow_id(value: object) -> str:
    workflow_id = _text(value, "the workflow id")
    if not workflow_id:
        raise _refused("the workflow id is empty: an address names a workflow")
    try:
        workflow_id.encode("utf-8")
    except UnicodeEncodeError:
        raise _refused("the workflow id cannot be encoded as UTF-8") from None
    return workflow_id


def _check_pending_key(value: object) -> str:
    pending_key = _text(value, "the pending key")
    if PENDING_KEY_PATTERN.fullmatch(pending_key) is None:
        raise _refused(f"the pending key must match [A-Za-z0-9_-]+, not {pending_key!r}")
    return pending_key


def _workflow_part(raw: bytes) -> str:
    """The workflow id's bytes as base64url, without padding."""
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


@dataclasses.dataclass(frozen=True)
class DecisionAddress:
    """A decision's address: the stable workflow id it lives in, and its pending key.

    Validated as it is built, so an ill-formed address cannot exist, whichever way it is
    built: by ``decode_decision_id``, by ``encode_decision_id``, or by this class.
    """

    workflow_id: str
    pending_key: str

    def __post_init__(self) -> None:
        _check_workflow_id(self.workflow_id)
        _check_pending_key(self.pending_key)


def encode_decision_id(workflow_id: str, pending_key: str) -> str:
    """The id of an address: the prefix, the workflow id's part, the separator, the key."""
    address = DecisionAddress(workflow_id, pending_key)
    part = _workflow_part(address.workflow_id.encode("utf-8"))
    return PREFIX + part + SEPARATOR + address.pending_key


def decode_decision_id(decision_id: str) -> DecisionAddress:
    """The address an id carries; a plain ValueError for every id that is not exactly one.

    The checks, in order: the prefix; exactly one separator; the workflow part's charset;
    its length (a decoder refuses one more than a multiple of four); that it is CANONICAL
    base64url — decoded, re-encoded and compared, because Python's own decoder accepts a
    part whose unused bits are set, and an address has one spelling; that its bytes are
    UTF-8; then the pending key's charset.
    """
    text = _text(decision_id, "the decision id")
    if not text.startswith(PREFIX):
        raise _refused(f"a decision id begins with {PREFIX!r}: {text[:40]!r}")
    rest = text[len(PREFIX) :]
    if rest.count(SEPARATOR) != 1:
        raise _refused(f"a decision id holds exactly one {SEPARATOR!r}: {text[:40]!r}")
    part, pending_key = rest.split(SEPARATOR)
    if _WORKFLOW_PART_PATTERN.fullmatch(part) is None:
        raise _refused(f"the workflow part of a decision id is [A-Za-z0-9_-]+: {part[:40]!r}")
    try:
        raw = base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    except ValueError:
        raise _refused(
            f"the workflow part of a decision id is not base64url: {part[:40]!r}"
        ) from None
    if _workflow_part(raw) != part:
        raise _refused(f"the workflow part of a decision id is not canonical base64url: {part!r}")
    try:
        workflow_id = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise _refused(f"the workflow part of a decision id is not UTF-8: {part!r}") from None
    return DecisionAddress(workflow_id, pending_key)
