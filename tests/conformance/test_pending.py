"""027 T404: `pending_operations.yaml` is the honest list of what no server emits yet.

The file is data: a mapping from each plane to the sorted operationIds that the owning service does
not emit. These rows pin what the list must say: its shape, the contract operations it names, that
no listed operation is emitted, that the listed and emitted ids together cover the contract, and
that it has not grown against `main`. The count pins are the snapshot taken at T404; a change that
implements operations lowers them, and then updates the pin in the same change.
"""

import subprocess

import pytest
import yaml
from emit_kit import PENDING, PLANES, REPO, contract_ids, emitted, operation_ids

TODAY = {"control-plane": 141, "data-plane": 35, "ingest": 15}


def pending() -> dict:
    assert PENDING.is_file(), f"{PENDING} is missing"
    return yaml.safe_load(PENDING.read_text(encoding="utf-8"))


def test_q01_the_file_maps_each_plane_to_a_sorted_list_of_unique_ids():
    data = pending()
    assert isinstance(data, dict), type(data)
    assert set(data) == set(PLANES), sorted(data)
    for plane in PLANES:
        ids = data[plane]
        assert isinstance(ids, list), plane
        assert all(isinstance(item, str) and item for item in ids), plane
        assert ids == sorted(ids), plane
        assert len(ids) == len(set(ids)), plane


@pytest.mark.parametrize("plane", PLANES)
def test_q02_pending_and_emitted_together_are_the_operations_the_three_planes_had_at_t404(plane):
    """The list only shrinks: an operation moves from pending to emitted, and is in one or other."""
    implemented = operation_ids(emitted(plane))
    assert len(pending()[plane]) + len(implemented) == TODAY[plane], (
        plane,
        len(pending()[plane]),
        len(implemented),
    )


@pytest.mark.parametrize("plane", PLANES)
def test_q03_every_listed_id_is_an_operation_of_its_contract(plane):
    listed = set(pending()[plane])
    assert listed <= set(contract_ids(plane)), sorted(listed - set(contract_ids(plane)))


@pytest.mark.parametrize("plane", PLANES)
def test_q04_no_listed_operation_is_emitted_by_its_server(plane):
    listed = set(pending()[plane])
    implemented = set(operation_ids(emitted(plane)))
    assert not listed & implemented, sorted(listed & implemented)


@pytest.mark.parametrize("plane", PLANES)
def test_q05_the_listed_and_the_emitted_ids_cover_the_contract_and_nothing_else(plane):
    listed = set(pending()[plane])
    implemented = set(operation_ids(emitted(plane)))
    contract = set(contract_ids(plane))
    assert implemented <= contract, sorted(implemented - contract)
    assert listed | implemented == contract, sorted(contract ^ (listed | implemented))


def test_q06_the_list_has_not_grown_against_main():
    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False)

    # the reference is `main`, else `origin/main`; neither is a skip: a checkout without them
    # cannot check the list, and it must say so rather than pass
    ref = next(
        (
            name
            for name in ("main", "origin/main")
            if git("rev-parse", "--verify", "--quiet", f"{name}^{{commit}}").returncode == 0
        ),
        None,
    )
    if ref is None:
        pytest.fail("neither main nor origin/main exists in this checkout: cannot compare the list")
    spec = f"{ref}:tests/conformance/pending_operations.yaml"
    if git("cat-file", "-e", spec).returncode != 0:
        pytest.skip(f"{ref} has no pending_operations.yaml: nothing to compare against")
    shown = git("show", spec)
    assert shown.returncode == 0, shown.stderr
    before = yaml.safe_load(shown.stdout)
    assert isinstance(before, dict), f"{ref}: the pending list is not a mapping"
    now = pending()
    for plane in PLANES:
        grown = set(now[plane]) - set(before.get(plane) or [])
        assert not grown, (plane, sorted(grown))


def test_q07_the_file_is_ascii_only():
    assert PENDING.read_text(encoding="utf-8").isascii()


@pytest.mark.parametrize(
    "operation", ["identity_listPats", "identity_createPat", "identity_revokePat"]
)
def test_q08_the_three_pat_operations_left_the_pending_list_and_are_emitted(operation):
    """T410b (CR-P3-07): the token routes are implemented, so the list drops them."""
    assert operation not in pending()["control-plane"], operation
    assert operation in set(operation_ids(emitted("control-plane"))), operation


@pytest.mark.parametrize("operation", ["projects_createProject", "projects_updateProject"])
def test_q09_the_project_create_and_update_left_the_pending_list_and_are_emitted(operation):
    """T412 part 2 (CR-P3-08): the project write routes are implemented, so the list drops them."""
    assert operation not in pending()["control-plane"], operation
    assert operation in set(operation_ids(emitted("control-plane"))), operation


def test_q10_the_member_role_change_left_the_pending_list_and_is_emitted():
    """T412 part 3 (CR-P3-09): changeMemberRole is implemented, so the list drops it."""
    assert "projects_changeMemberRole" not in pending()["control-plane"]
    assert "projects_changeMemberRole" in set(operation_ids(emitted("control-plane")))


def test_q11_the_secret_ref_lookup_left_the_pending_list_and_is_emitted():
    """T418 part 2 (CR-P3-11): lookups_resolveSecretRef is implemented, so the list drops it."""
    assert "lookups_resolveSecretRef" not in pending()["ingest"]
    assert "lookups_resolveSecretRef" in set(operation_ids(emitted("ingest")))


def test_q12_the_three_artifact_operations_left_the_pending_list_and_are_emitted():
    """T426: artifacts_listArtifacts, artifacts_getArtifact and artifacts_getArtifactContent are
    served by the data plane, so the list drops them."""
    arts = {"artifacts_listArtifacts", "artifacts_getArtifact", "artifacts_getArtifactContent"}
    assert not arts & set(pending()["data-plane"]), sorted(arts & set(pending()["data-plane"]))
    assert arts <= set(operation_ids(emitted("data-plane"))), sorted(arts)
