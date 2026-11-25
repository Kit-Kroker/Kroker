"""The file-size ratchet (B0 §2.3).

Every test here drives the pure core -- physical_lines, is_checked,
evaluate -- so none of them touch git or write to the tree.
"""

from __future__ import annotations

from scripts.check_file_size import CEILING, evaluate, is_checked, physical_lines


def test_physical_lines_counts_a_final_unterminated_line():
    # The reason `wc -l` is not an implementation of the spec's definition:
    # it counts newlines, so it reports 1 for the second case, not 2.
    assert physical_lines(b"a\nb\n") == 2
    assert physical_lines(b"a\nb") == 2


def test_physical_lines_of_empty_file_is_zero():
    assert physical_lines(b"") == 0


def test_physical_lines_returns_none_for_binary():
    assert physical_lines(b"pre\x00post") is None


def test_in_scope_paths_are_checked():
    assert is_checked("src/sdlc/workflows/feature.py")
    assert is_checked("tests/test_something.py")
    assert is_checked("scripts/check_file_size.py")
    assert is_checked("docs/features/clarify.md")
    assert is_checked("ROADMAP.md")


def test_write_once_records_are_exempt():
    assert not is_checked("docs/superpowers/plans/2026-08-31-crew-step-2.md")
    assert not is_checked("docs/superpowers/specs/2026-09-01-e50-design.md")


def test_verbatim_vendored_data_is_exempt():
    assert not is_checked("tests/fixtures/hindsight-openapi.json")
    assert not is_checked(
        "benchmarks/cases/deveval-geotext/reference/geotext/data_file/cities15000.txt"
    )


def test_generated_and_machine_managed_files_are_exempt():
    assert not is_checked("records/2026-07-12-factory-console/support.js")
    assert not is_checked("uv.lock")
    assert not is_checked("interfaces/dashboard/frontend/package-lock.json")


def test_benchmark_corpus_is_out_but_its_reader_is_in():
    assert not is_checked("benchmarks/cases/cat-cafe-monitoring/oracle/test_risk.py")
    assert is_checked("src/sdlc/benchmarks/importers/deveval.py")


def test_new_file_over_the_ceiling_is_rejected():
    errors, baseline = evaluate({"src/new.py": CEILING + 1}, {}, prune=False)
    assert errors and "src/new.py" in errors[0]
    assert baseline == {}


def test_new_file_under_the_ceiling_passes():
    errors, baseline = evaluate({"src/new.py": CEILING}, {}, prune=False)
    assert errors == []
    assert baseline == {}


def test_baselined_file_that_grew_is_rejected():
    errors, baseline = evaluate(
        {"src/sdlc/activities.py": 1431}, {"src/sdlc/activities.py": 1430}, prune=False
    )
    assert errors and "grew" in errors[0]
    assert baseline == {"src/sdlc/activities.py": 1430}


def test_baselined_file_held_at_its_size_passes():
    errors, baseline = evaluate(
        {"src/sdlc/activities.py": 1430}, {"src/sdlc/activities.py": 1430}, prune=False
    )
    assert errors == []
    assert baseline == {"src/sdlc/activities.py": 1430}


def test_baselined_file_that_shrank_tightens_its_entry():
    errors, baseline = evaluate(
        {"src/sdlc/activities.py": 1200}, {"src/sdlc/activities.py": 1430}, prune=False
    )
    assert errors == []
    assert baseline == {"src/sdlc/activities.py": 1200}


def test_baselined_file_that_dropped_under_the_ceiling_leaves_the_baseline():
    errors, baseline = evaluate({"ROADMAP.md": 500}, {"ROADMAP.md": 1647}, prune=False)
    assert errors == []
    assert baseline == {}


def test_prune_drops_entries_for_files_that_are_gone():
    errors, baseline = evaluate(
        {"src/sdlc/activities.py": 1430},
        {"src/sdlc/activities.py": 1430, "src/sdlc/deleted.py": 1100},
        prune=True,
    )
    assert errors == []
    assert baseline == {"src/sdlc/activities.py": 1430}


def test_without_prune_an_unseen_entry_survives():
    # The hook only sees staged files, so absence is not evidence of deletion.
    errors, baseline = evaluate({}, {"src/sdlc/activities.py": 1430}, prune=False)
    assert errors == []
    assert baseline == {"src/sdlc/activities.py": 1430}


# --- T004 (R-23): api/ joins the ratchet; generated API code is exempt. ---


def test_api_contract_roots_and_path_files_are_checked():
    # R-23: api/ is in scope, so the OpenAPI roots and their path fragments are governed.
    assert is_checked("api/control-plane/openapi.yaml")
    assert is_checked("api/data-plane/paths/board.yaml")


def test_api_conventions_oracle_plugin_fixtures_and_examples_are_checked():
    # R-23: examples stay in scope (they are small); conventions, oracle, plugin and rule
    # fixtures are hand-written and governed like any other source.
    assert is_checked("api/CONVENTIONS.md")
    assert is_checked("api/permissions.yaml")
    assert is_checked("api/redocly/plugins/kroker.js")
    assert is_checked("api/redocly/tests/fixtures/permission-required/bad.yaml")
    assert is_checked("api/examples/control-plane/identity/operation.case.yaml")


def test_kroker_api_generated_dtos_are_exempt_including_nested_modules():
    # R-23: src/kroker_api/* is generated pydantic DTOs, exempt at every depth.
    assert not is_checked("src/kroker_api/__init__.py")
    assert not is_checked("src/kroker_api/control_plane/identity.py")
    assert not is_checked("src/kroker_api/agent_gateway/models.py")


def test_dashboard_generated_api_client_is_exempt_at_every_depth():
    # R-23: interfaces/dashboard/frontend/src/api/generated/* is generated, exempt at any depth.
    assert not is_checked(
        "interfaces/dashboard/frontend/src/api/generated/control-plane/schema.d.ts"
    )
    assert not is_checked("interfaces/dashboard/frontend/src/api/generated/control-plane/client.ts")
    assert not is_checked("interfaces/dashboard/frontend/src/api/generated/data-plane/schema.d.ts")
    assert not is_checked("interfaces/dashboard/frontend/src/api/generated/msw/handlers.ts")
    assert not is_checked("interfaces/dashboard/frontend/src/api/generated/msw/coverage.test.ts")


# --- T004 chaos: where the scope change could go wrong. ---
# Each guard is paired with an assertion that only holds once the change lands,
# so a guard cannot pass vacuously against the unextended scope.

_DASH = "interfaces/dashboard/frontend/src/api"


def test_api_prefix_matches_only_at_the_start_of_the_path():
    # R-23: "api/" is a prefix, not a substring; look-alikes and nested api/ dirs stay out.
    assert is_checked("api/x.yaml")
    assert not is_checked("apis/x.yaml")
    assert not is_checked("openapi/x.yaml")
    assert not is_checked("tools/api/x.py")


def test_hand_written_dashboard_api_layer_stays_checked():
    # R-23: only generated/ is exempt; the hand-written layer beside it is governed.
    assert not is_checked(f"{_DASH}/generated/control-plane/client.ts")
    for name in ("client.ts", "errors.ts", "poll.ts", "board.api.ts"):
        assert is_checked(f"{_DASH}/{name}"), name


def test_dashboard_exemption_does_not_leak_to_neighbouring_trees():
    # R-23: the exemption is anchored to the dashboard workspace and to src/api/generated.
    assert not is_checked(f"{_DASH}/generated/x.ts")
    assert is_checked("src/api/client.py")
    assert is_checked("src/api/generated/x.py")
    assert is_checked("interfaces/ui/src/api/client.ts")
    assert is_checked("interfaces/ui/src/api/generated/x.ts")
    assert is_checked("interfaces/dashboard/frontend/src/generated/x.ts")
    assert is_checked("interfaces/dashboard/frontend/api/generated/x.ts")


def test_generated_exemption_needs_the_exact_generated_segment():
    # R-23: "generated" elsewhere in the path (or as a prefix of a segment) is not exempt.
    assert not is_checked(f"{_DASH}/generated/x.ts")
    assert is_checked(f"{_DASH}/generated-helpers/x.ts")
    assert is_checked("interfaces/dashboard/frontend/src/generated/api/x.ts")
    assert is_checked(f"{_DASH}/generatedx/x.ts")
    assert is_checked(f"{_DASH}/client.generated.ts")


def test_kroker_api_exemption_needs_the_package_directory_segment():
    # R-23: the exemption is "src/kroker_api/*"; a same-prefixed file or package is governed.
    assert not is_checked("src/kroker_api/x.py")
    assert is_checked("src/kroker_api.py")
    assert is_checked("src/kroker_api_tests/x.py")
    assert is_checked("src/kroker_apix/x.py")
    assert is_checked("src/sdlc/kroker_api/x.py")
    assert is_checked("tests/kroker_api/test_x.py")


def test_generators_of_the_exempt_output_stay_governed():
    # R-23: the code that produces exempt output is itself under the ceiling.
    assert not is_checked("src/kroker_api/control_plane/identity.py")
    assert is_checked("tests/contracts/test_codegen.py")
    assert is_checked("scripts/contracts/codegen.py")


def test_exemption_wins_over_the_api_prefix():
    # R-23 + existing patterns: a path in api/ under node_modules or a lock file is exempt.
    assert is_checked("api/x.yaml")
    assert not is_checked("api/node_modules/x/index.js")
    assert not is_checked("api/package-lock.json")
    assert not is_checked("api/dist/bundle.js")
