"""The `dec_` codec: sdlc.contracts.ids (CR-02; api/CONVENTIONS.md 67-74; T032).

This file pins the decision id: its round trip, its vectors, its refusals, its forge and
its surface. H01-H14 are written by qa-happy (T032) and C01-C20 by qa-chaos (T032); H13-H14
and C16-C20 came by addendum, after amendments of the contract. The codec is imported inside
each test, never at the top of the file, so that red is one failure per test, each with its
type. The workflow part of every id in these tests is the standard library's encoding, not a
codec of this file's.
"""

import ast
import base64
import dataclasses
import inspect
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]


def _ids():
    """The codec, imported inside each test: red is one failure per test, each with its type."""
    from sdlc.contracts import ids

    return ids


# --- T032: H01–H12, written by qa-happy ---


def _w(workflow_id: str) -> str:
    """The workflow part the standard library gives for a workflow id: base64url, no padding."""
    return base64.urlsafe_b64encode(workflow_id.encode("utf-8")).decode("ascii").rstrip("=")


# The cases the tests below reuse: H04's path-unsafe ids, H05's long and short ones, and every
# (workflow id, pending key) pair that H01-H06 name.
PATH_UNSAFE = [("a/b?c#d.e", "gate_1"), ("flux — résumé", "gate_1")]
LONG_AND_SHORT = [
    ("w" * 300, "k" * 100),
    ("wf-1", "A"),
    ("wf-1", "z"),
    ("wf-1", "0"),
    ("wf-1", "-_"),
    ("wf-1", "_"),
]
H01_TO_H06 = [
    ("wf-1", "gate_1"),
    ("factory/7", "k"),
    *PATH_UNSAFE,
    *LONG_AND_SHORT,
    ("wf-1", "a-b_C9"),
    ("wf-1", "Key"),
    ("wf-1", "key"),
]


# H01 — I3, I4: the round trip; the two attributes of the address read back as given.
def test_h01_a_decision_id_round_trips_to_its_address():
    ids = _ids()
    address = ids.decode_decision_id(ids.encode_decision_id("wf-1", "gate_1"))
    assert address == ids.DecisionAddress("wf-1", "gate_1")
    assert (address.workflow_id, address.pending_key) == ("wf-1", "gate_1")


# H02 — I7: the first vector, encoded and decoded.
def test_h02_the_first_vector_encodes_and_decodes():
    ids = _ids()
    assert ids.encode_decision_id("wf-1", "gate_1") == "dec_d2YtMQ.gate_1"
    assert ids.decode_decision_id("dec_d2YtMQ.gate_1") == ids.DecisionAddress("wf-1", "gate_1")


# H03 — I7: the second vector, and <w> is the standard library's encoding of the workflow id.
def test_h03_the_second_vector_and_w_is_the_standard_librarys():
    ids = _ids()
    assert ids.encode_decision_id("factory/7", "k") == "dec_ZmFjdG9yeS83.k"
    assert ids.encode_decision_id("factory/7", "k") == "dec_" + _w("factory/7") + ".k"


# H04 — I3: a workflow id that is not path-safe round-trips; its id is path-safe, one `.`.
def test_h04_a_path_unsafe_workflow_id_round_trips_to_a_path_safe_id():
    ids = _ids()
    for workflow_id, key in PATH_UNSAFE:
        decision_id = ids.encode_decision_id(workflow_id, key)
        assert ids.decode_decision_id(decision_id) == ids.DecisionAddress(workflow_id, key)
        assert ids.DECISION_ID_PATTERN.fullmatch(decision_id), decision_id
        assert not set("/?#") & set(decision_id), decision_id
        assert decision_id.count(".") == 1, decision_id


# H05 — I3: a 300-character workflow id with a 100-character key, and short keys, round-trip.
def test_h05_long_and_short_ids_round_trip():
    ids = _ids()
    for workflow_id, key in LONG_AND_SHORT:
        address = ids.decode_decision_id(ids.encode_decision_id(workflow_id, key))
        assert address == ids.DecisionAddress(workflow_id, key), key


# H06 — I3: the pending key is used verbatim; no case is folded.
def test_h06_the_pending_key_is_verbatim_and_case_sensitive():
    ids = _ids()
    for key in ("a-b_C9", "Key"):
        decoded = ids.decode_decision_id(ids.encode_decision_id("wf-1", key))
        assert decoded == ids.DecisionAddress("wf-1", key), key
    assert ids.encode_decision_id("wf-1", "Key") != ids.encode_decision_id("wf-1", "key")
    assert ids.DecisionAddress("wf-1", "Key") != ids.DecisionAddress("wf-1", "key")


# H07 — I2: DecisionAddress is a frozen dataclass of two fields, equal by value.
def test_h07_decision_address_is_a_frozen_value_type():
    ids = _ids()
    address_type = ids.DecisionAddress
    assert dataclasses.is_dataclass(address_type)
    assert [f.name for f in dataclasses.fields(address_type)] == ["workflow_id", "pending_key"]
    address = address_type("wf-1", "gate_1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        address.pending_key = "gate_2"
    twin = address_type("wf-1", "gate_1")
    assert address == twin
    assert hash(address) == hash(twin)
    assert address != address_type("wf-1", "gate_2")


# H08 — I4: decode is the exact inverse of encode, for the ids of H04 and H05.
def test_h08_encode_reproduces_every_id_that_decode_accepts():
    ids = _ids()
    for workflow_id, key in PATH_UNSAFE + LONG_AND_SHORT:
        decision_id = ids.encode_decision_id(workflow_id, key)
        address = ids.decode_decision_id(decision_id)
        assert ids.encode_decision_id(address.workflow_id, address.pending_key) == decision_id


# H09 — I5: the codec's pattern is the API's DecisionRef pattern; the ids of H01-H06 match it.
def test_h09_the_codec_pattern_is_the_apis_decision_ref_pattern():
    ids = _ids()
    core_path = REPO / "api/control-plane/components/schemas/core/core.yaml"
    core = yaml.safe_load(core_path.read_text(encoding="utf-8"))
    assert ids.DECISION_ID_PATTERN.pattern == core["DecisionRef"]["properties"]["id"]["pattern"]
    for workflow_id, key in H01_TO_H06:
        decision_id = ids.encode_decision_id(workflow_id, key)
        assert ids.DECISION_ID_PATTERN.fullmatch(decision_id), decision_id


# H10 — I6: the forge. A hand-built id for an address never encoded decodes to that address.
def test_h10_a_hand_built_id_decodes_to_its_address():
    ids = _ids()
    forged = "dec_" + _w("someone-elses/workflow") + ".opened"
    assert ids.decode_decision_id(forged) == (
        ids.DecisionAddress("someone-elses/workflow", "opened")
    )


# H11 — I5, I6: no secret in the surface: the two signatures, and the module's imports.
def test_h11_the_surface_takes_no_key_and_imports_three_standard_modules():
    ids = _ids()
    encode = inspect.signature(ids.encode_decision_id)
    assert list(encode.parameters) == ["workflow_id", "pending_key"]
    decode = inspect.signature(ids.decode_decision_id)
    assert list(decode.parameters) == ["decision_id"]
    tree = ast.parse((REPO / "src/sdlc/contracts/ids.py").read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported == {"base64", "dataclasses", "re"}


# H12 — I5: the constants, the public names, and the prefix and separator of every id of H01-H06.
def test_h12_the_constants_and_the_public_names():
    ids = _ids()
    assert ids.PREFIX == "dec_"
    assert ids.SEPARATOR == "."
    assert ids.PENDING_KEY_PATTERN.pattern == "[A-Za-z0-9_-]+"
    assert list(ids.__all__) == [
        "DECISION_ID_PATTERN",
        "DecisionAddress",
        "PENDING_KEY_PATTERN",
        "PREFIX",
        "SEPARATOR",
        "decode_decision_id",
        "encode_decision_id",
    ]
    for workflow_id, key in H01_TO_H06:
        decision_id = ids.encode_decision_id(workflow_id, key)
        assert decision_id.startswith(ids.PREFIX), decision_id
        assert decision_id.count(ids.SEPARATOR) == 1, decision_id


# --- T032: C01–C15, appended by qa-chaos ---


# The refused inputs of C01-C03 and C06-C10, each row's own list; C13 walks all of them again.
KEYS_WITH_THE_SEPARATOR = ["a.b", "a.b.c", ".a", "a."]
EMPTY_PARTS = [("", "k"), ("wf-1", "")]
OUTSIDE_THE_KEY_CHARSET = [" ", "+", "/", "=", ":", "é", "\n", "#", "?"]
NO_PREFIX_OR_UNTRIMMED = [
    "d2YtMQ.gate_1",
    "dec_d2YtMQ",
    "DEC_d2YtMQ.gate_1",
    "",
    " dec_d2YtMQ.gate_1",
    "dec_d2YtMQ.gate_1 ",
    "dec_d2YtMQ.gate_1\n",
]
NOT_ONE_SEPARATOR = ["dec_a.b.c", "dec_.gate_1", "dec_d2YtMQ.", "dec_..x", "dec_d2YtMQ.gate_1."]
OUTSIDE_THE_W_CHARSET = ["dec_d2Yt+MQ.gate_1", "dec_d2Yt/MQ.gate_1", "dec_d2Yt=MQ.gate_1"]
UNUSED_BITS_SET = "dec_d2YtMR.gate_1"
ONE_OVER_A_MULTIPLE_OF_FOUR = ["dec_A.gate_1", "dec_d2YtM.gate_1"]


# C01 — I3: THE SEPARATOR IN THE KEY is refused on encode.
def test_c01_a_pending_key_holding_the_separator_is_refused():
    ids = _ids()
    for key in KEYS_WITH_THE_SEPARATOR:
        with pytest.raises(ValueError):
            ids.encode_decision_id("wf-1", key)
            pytest.fail(f"encoded the key {key!r}")


# C02 — I3: an empty workflow id and an empty pending key are refused.
def test_c02_an_empty_part_is_refused():
    ids = _ids()
    for workflow_id, key in EMPTY_PARTS:
        with pytest.raises(ValueError):
            ids.encode_decision_id(workflow_id, key)
            pytest.fail(f"encoded {(workflow_id, key)!r}")


# C03 — I3: the key's charset, one character at a time, on encode and on decode.
def test_c03_one_character_outside_the_key_charset_is_refused_both_ways():
    ids = _ids()
    for character in OUTSIDE_THE_KEY_CHARSET:
        with pytest.raises(ValueError):
            ids.encode_decision_id("wf-1", "k" + character)
            pytest.fail(f"encoded a key holding {character!r}")
        with pytest.raises(ValueError):
            ids.decode_decision_id("dec_d2YtMQ." + character)
            pytest.fail(f"decoded the key {character!r}")


# C04 — I3, I4: an argument that is not a str is a TypeError.
def test_c04_a_wrong_type_is_a_type_error():
    ids = _ids()
    for arguments in [(None, "k"), (b"wf-1", "k"), ("wf-1", 1), ("wf-1", ["k"])]:
        with pytest.raises(TypeError):
            ids.encode_decision_id(*arguments)
            pytest.fail(f"encoded {arguments!r}")
    for argument in [None, b"dec_d2YtMQ.gate_1", 1]:
        with pytest.raises(TypeError):
            ids.decode_decision_id(argument)
            pytest.fail(f"decoded {argument!r}")


# C05 — I3: a lone surrogate cannot be encoded as UTF-8.
def test_c05_a_workflow_id_that_utf8_cannot_encode_is_refused():
    ids = _ids()
    with pytest.raises(ValueError):
        ids.encode_decision_id("\ud800", "k")


# C06 — I4.1: no prefix is a fault, and nothing is trimmed.
def test_c06_a_missing_prefix_or_surrounding_space_is_refused():
    ids = _ids()
    for decision_id in NO_PREFIX_OR_UNTRIMMED:
        with pytest.raises(ValueError):
            ids.decode_decision_id(decision_id)
            pytest.fail(f"decoded {decision_id!r}")


# C07 — I4.2: exactly one separator after the prefix, with something on each side.
def test_c07_anything_but_one_separator_between_two_parts_is_refused():
    ids = _ids()
    for decision_id in NOT_ONE_SEPARATOR:
        with pytest.raises(ValueError):
            ids.decode_decision_id(decision_id)
            pytest.fail(f"decoded {decision_id!r}")


# C08 — I4.3: the workflow part holds only the base64url characters, no padding.
def test_c08_a_character_outside_the_workflow_part_charset_is_refused():
    ids = _ids()
    for decision_id in OUTSIDE_THE_W_CHARSET:
        with pytest.raises(ValueError):
            ids.decode_decision_id(decision_id)
            pytest.fail(f"decoded {decision_id!r}")


# C09 — I4.4: not canonical, unused bits set: Python's decoder takes it, the codec does not.
def test_c09_a_workflow_part_with_unused_bits_set_is_refused():
    ids = _ids()
    assert base64.urlsafe_b64decode("d2YtMR" + "==") == b"wf-1"
    with pytest.raises(ValueError):
        ids.decode_decision_id(UNUSED_BITS_SET)


# C10 — I4.4: not canonical, a length one more than a multiple of four.
def test_c10_a_workflow_part_of_an_impossible_length_is_refused():
    ids = _ids()
    for decision_id in ONE_OVER_A_MULTIPLE_OF_FOUR:
        with pytest.raises(ValueError):
            ids.decode_decision_id(decision_id)
            pytest.fail(f"decoded {decision_id!r}")


# C11 — I3: the codec is injective: two different pairs never share an id.
def test_c11_two_different_pairs_never_share_an_id():
    ids = _ids()
    # Near neighbours: case, a trailing space or NUL, and one letter composed and decomposed.
    workflow_ids = ["wf-1", "wf-2", "WF-1", "wf-1 ", "wf-1\x00", "wf/1", "wf.1", "é", "é"]
    keys = ["gate_1", "gate_2", "Gate_1", "gate-1", "k", "-", "_"]
    encoded = {(w, k): ids.encode_decision_id(w, k) for w in workflow_ids for k in keys}
    assert len(encoded) == len(workflow_ids) * len(keys)
    assert len(set(encoded.values())) == len(encoded)


# C12 — I6: the forge's other two sides: either part may be swapped by hand.
def test_c12_an_id_with_one_part_swapped_decodes_to_the_swapped_address():
    ids = _ids()
    prefix_and_w, key = ids.encode_decision_id("wf-1", "gate_1").split(".")
    assert key == "gate_1"
    assert ids.decode_decision_id(prefix_and_w + ".gate_2") == (
        ids.DecisionAddress("wf-1", "gate_2")
    )
    assert ids.decode_decision_id("dec_" + _w("wf-2") + "." + key) == (
        ids.DecisionAddress("wf-2", "gate_1")
    )


# C13 — I3, I4: every refusal is exactly ValueError, or exactly TypeError, with a message.
def test_c13_every_refusal_is_the_exact_type_and_says_something():
    ids = _ids()
    encode, decode = ids.encode_decision_id, ids.decode_decision_id
    refused_values = [
        *[(encode, ("wf-1", key)) for key in KEYS_WITH_THE_SEPARATOR],
        *[(encode, pair) for pair in EMPTY_PARTS],
        *[(encode, ("wf-1", "k" + character)) for character in OUTSIDE_THE_KEY_CHARSET],
        *[(decode, ("dec_d2YtMQ." + character,)) for character in OUTSIDE_THE_KEY_CHARSET],
        *[(decode, (decision_id,)) for decision_id in NO_PREFIX_OR_UNTRIMMED],
        *[(decode, (decision_id,)) for decision_id in NOT_ONE_SEPARATOR],
        *[(decode, (decision_id,)) for decision_id in OUTSIDE_THE_W_CHARSET],
        (decode, (UNUSED_BITS_SET,)),
        *[(decode, (decision_id,)) for decision_id in ONE_OVER_A_MULTIPLE_OF_FOUR],
    ]
    refused_types = [
        (encode, (None, "k")),
        (encode, (b"wf-1", "k")),
        (encode, ("wf-1", 1)),
        (encode, ("wf-1", ["k"])),
        (decode, (None,)),
        (decode, (b"dec_d2YtMQ.gate_1",)),
        (decode, (1,)),
    ]
    for expected, refusals in [(ValueError, refused_values), (TypeError, refused_types)]:
        for function, arguments in refusals:
            call = f"{function.__name__}{arguments!r}"
            with pytest.raises(expected) as raised:
                function(*arguments)
                pytest.fail(f"accepted: {call}")
            assert type(raised.value) is expected, f"{call}: {type(raised.value).__name__}"
            assert str(raised.value) != "", call


# C14 — I2: the class refuses what the functions refuse.
def test_c14_the_address_class_refuses_an_ill_formed_address():
    ids = _ids()
    for expected, arguments in [
        (ValueError, ("", "k")),
        (ValueError, ("wf-1", "")),
        (ValueError, ("wf-1", "a.b")),
        (ValueError, ("\ud800", "k")),
        (TypeError, (None, "k")),
        (TypeError, ("wf-1", None)),
    ]:
        with pytest.raises(expected):
            ids.DecisionAddress(*arguments)
            pytest.fail(f"built DecisionAddress{arguments!r}")


# C15 — I4: decoding is stable: id, address, the same id, an equal address.
def test_c15_decode_encode_decode_is_stable():
    ids = _ids()
    for decision_id in [
        "dec_d2YtMQ.gate_1",
        "dec_ZmFjdG9yeS83.k",
        "dec_" + _w("a/b?c#d.e") + ".gate_1",
        "dec_" + _w("a/b?c#d.e") + ".k",
    ]:
        address = ids.decode_decision_id(decision_id)
        again = ids.encode_decision_id(address.workflow_id, address.pending_key)
        assert again == decision_id
        assert ids.decode_decision_id(again) == address, decision_id


# --- T032: C16–C17, appended by qa-chaos (addendum 1, after Amendment 2) ---


# C16 — I4.4: canonical bytes that are not UTF-8 are refused: dec__w.k and dec_7aCA.k.
def test_c16_canonical_bytes_that_are_not_utf8_are_refused_with_a_plain_value_error():
    ids = _ids()
    for raw in (b"\xff", b"\xed\xa0\x80"):
        part = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        padded = part + "=" * (-len(part) % 4)
        again = base64.urlsafe_b64encode(base64.urlsafe_b64decode(padded)).decode("ascii")
        assert again.rstrip("=") == part, raw
        decision_id = f"dec_{part}.k"
        with pytest.raises(ValueError) as raised:
            ids.decode_decision_id(decision_id)
            pytest.fail(f"decoded {decision_id!r}")
        assert type(raised.value) is ValueError, f"{decision_id}: {type(raised.value).__name__}"


# C17 — I2, I3: the lone surrogate is a plain ValueError, never UnicodeEncodeError.
def test_c17_a_lone_surrogate_is_refused_with_a_plain_value_error():
    ids = _ids()
    for function in (ids.encode_decision_id, ids.DecisionAddress):
        with pytest.raises(ValueError) as raised:
            function("\ud800", "k")
            pytest.fail(f"{function.__name__} accepted a lone surrogate")
        assert type(raised.value) is ValueError, (
            f"{function.__name__}: {type(raised.value).__name__}"
        )


# --- T032: C18, appended by qa-chaos (addendum 2, after Amendment 3) ---


# C18 — I2; Amendment 2: the class refuses by the exact types, never a subclass.
def test_c18_the_address_class_refuses_by_the_exact_types():
    ids = _ids()
    for expected, arguments in [
        (ValueError, ("", "k")),
        (ValueError, ("wf-1", "")),
        (ValueError, ("wf-1", "a.b")),
        (TypeError, (None, "k")),
        (TypeError, ("wf-1", None)),
    ]:
        call = f"DecisionAddress{arguments!r}"
        with pytest.raises(expected) as raised:
            ids.DecisionAddress(*arguments)
            pytest.fail(f"built {call}")
        assert type(raised.value) is expected, f"{call}: {type(raised.value).__name__}"


# --- T032: H13–H14, appended by qa-happy (addendum 1, after Amendment 4) ---


# H13 — I3, I7: the URL-safe alphabet, not the standard one: the standard alphabet writes a
# `/` or a `+` for these ids' bytes; the codec writes neither, and encodes with the URL-safe one.
def test_h13_the_url_safe_alphabet_is_the_one_written():
    ids = _ids()
    for workflow_id in ("???", "~~~"):
        standard = base64.b64encode(workflow_id.encode("utf-8")).decode("ascii")
        assert set("/+") & set(standard), f"{workflow_id!r} standard: {standard}"
        decision_id = ids.encode_decision_id(workflow_id, "k")
        assert decision_id == "dec_" + _w(workflow_id) + ".k", decision_id
        assert ids.DECISION_ID_PATTERN.fullmatch(decision_id), decision_id
        assert not set("/+") & set(decision_id), decision_id


# H14 — I3, I4: every byte-length class round-trips: parts that need two `=`, one, or none.
def test_h14_every_byte_length_class_round_trips():
    ids = _ids()
    for workflow_id in ("a", "ab", "abc", "abcd", "abcde", "abcdef", "abcdefg"):
        decision_id = ids.encode_decision_id(workflow_id, "k")
        address = ids.decode_decision_id(decision_id)
        assert address == ids.DecisionAddress(workflow_id, "k"), workflow_id
        assert ids.encode_decision_id(address.workflow_id, address.pending_key) == decision_id


# --- T032: C19, appended by qa-chaos (addendum 3, after Amendment 5) ---


# C19 — I2: the class's key rule is the whole pattern; a non-string is not only None.
def test_c19_the_address_class_applies_the_whole_key_rule_and_refuses_every_non_string():
    ids = _ids()
    for expected, arguments in [
        (ValueError, ("wf-1", "a b")),
        (ValueError, ("wf-1", "k\n")),
        (ValueError, ("wf-1", "k+")),
        (TypeError, (b"wf-1", "k")),
        (TypeError, ("wf-1", b"k")),
        (TypeError, ("wf-1", 1)),
    ]:
        call = f"DecisionAddress{arguments!r}"
        with pytest.raises(expected) as raised:
            ids.DecisionAddress(*arguments)
            pytest.fail(f"built {call}")
        assert type(raised.value) is expected, f"{call}: {type(raised.value).__name__}"


# --- T032: C20, appended by qa-chaos (addendum 4, after Amendment 6) ---


# C20 — I2, I3: the key's charset is ASCII: a letter or a digit from outside it is refused.
def test_c20_the_address_class_refuses_a_non_ascii_letter_or_digit_in_the_key():
    ids = _ids()
    # The second key is U+0663, ARABIC-INDIC DIGIT THREE.
    for key in ("é", "٣"):
        with pytest.raises(ValueError) as raised:
            ids.DecisionAddress("wf-1", key)
            pytest.fail(f"built DecisionAddress('wf-1', {key!r})")
        assert type(raised.value) is ValueError, f"{key!r}: {type(raised.value).__name__}"
