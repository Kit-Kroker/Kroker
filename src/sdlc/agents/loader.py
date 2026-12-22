"""Agent registry (FR-201) + the ADR-6 anti-collusion validator (FR-204).

The registry is a directory of role folders (agents/<role>/), one per role,
where the directory name IS the role name. Loading it and running
validate_registry() at worker boot is what gives the model-family inequality
invariant teeth — a same-family dev/reviewer config cannot boot a worker.

Resolution deliberately contains no __file__: the registry's location has no
relationship to where this package is installed. Under `pip install .` the
package lands in site-packages, which is why the old
parents[3]/config/agents.yaml walk resolved to a path that never existed in
the image. Order: explicit arg -> $SDLC_AGENTS_DIR -> repo-root discovery.
"""

from __future__ import annotations

import importlib.util
import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from ..core.models import RoleConfig
from ..pools import ROLE_CLASSES, QueueClass
from .model_ids import route_layer, single_retry_layer

if TYPE_CHECKING:  # pydantic_ai import is not free
    from pydantic_ai import Agent

AGENTS_DIR_ENV = "SDLC_AGENTS_DIR"
# Renamed from SDLC_AGENTS_CONFIG: the value's meaning changed from a single
# YAML file to a directory. Accepting the old name silently would let a stale
# value resolve a file where a directory is expected and fail somewhere less
# obvious than boot.
LEGACY_AGENTS_ENV = "SDLC_AGENTS_CONFIG"

# Marker files that identify a repo checkout. Two, not one: `pyproject.toml`
# alone matches any Python project we happen to be cwd'd into.
_ROOT_MARKERS = ("pyproject.toml", "agents/registry.yaml")

# Harness-execution roles. Keys fixed by DevTask.role
# (Literal["dev","test","devops"], models.py:144). PipelineConfig.roles
# mirrors exactly this set — see _validate_pipeline_mirror.
HARNESS_ROLES = frozenset({"dev", "test", "devops"})

# Proposer roles, one per agent in agents/roles.py. 'devops_planner' PLANS
# devops tasks; the 'devops' harness role above RUNS them.
PROPOSER_ROLES = frozenset(
    {
        "clarify",
        "architect",
        "planner",
        "qa",
        "reviewer",
        "analyst",
        "merge_verdict",
        "devops_planner",
    }
)

REQUIRED_ROLES = HARNESS_ROLES | PROPOSER_ROLES

# Roles the pipeline can run WITHOUT, but which are still known directories.
# 'research' is the first entry: research_enabled defaults False so the
# pipeline boots without running the stage, but agents/research/ is still a
# KNOWN directory so the unknown-directory check keeps biting. This EXTENDS
# the fail-closed check; it does not weaken it. 'discover' joins for the same
# reason at a different tier (E-48 DD7): it is an ASSESSMENT-only role, and
# making it required would fail boot on a feature-only deployment. 'risk'
# joins it for the identical reason at the next phase (E-49 RD7).
# 'constitution' joins as an opt-in-flag stage (FR-112): the drafter runs
# only when the run enables it, but its folder is KNOWN so the graph node
# type's role cross-check resolves. 'product' joins for the same reason at
# the next stage (FR-113, requirements).
OPTIONAL_ROLES: frozenset[str] = frozenset(
    {
        "research",
        "deep_review",
        "handoff",
        "adversary",
        "discover",
        "risk",
        "constitution",
        "product",
        # 023a: the DAPER maintenance loop's repair proposer (R8). A
        # proposer, never a judge; present iff agents/maintainer/ ships.
        "maintainer",
    }
)

# REQUIRED_ROLES gates PRESENCE (a missing one fails boot).
# KNOWN_ROLES gates RECOGNITION (an unknown directory fails boot).
KNOWN_ROLES = REQUIRED_ROLES | OPTIONAL_ROLES


class RegistryError(ValueError):
    """A registry that violates a structural invariant (missing role, or an
    ADR-6 same-family developer/reviewer pairing)."""


def model_family(model: str) -> str:
    """Provider/family prefix of a Pydantic AI model id. Splits on the first
    ':' or '/': 'anthropic:glm-5.2' -> 'anthropic';
    'zai-coding-plan/glm-5.2' -> 'zai-coding-plan'. Case-insensitive."""
    return re.split(r"[:/]", model, maxsplit=1)[0].strip().lower()


def model_id(model: str) -> str:
    """The model itself, with any provider prefix stripped:
    'anthropic:glm-5.2' -> 'glm-5.2'; 'zai-coding-plan/glm-5.2' -> 'glm-5.2'.
    A string with no separator IS the id. Case-insensitive.

    model_family() answers "who serves it"; this answers "what is it". The
    adversary's constraint needs the second: two prefixes over the same
    weights decorrelate nothing.
    """
    parts = re.split(r"[:/]", model, maxsplit=1)
    return parts[-1].strip().lower()


def _discover_agents_dir() -> Path | None:
    """Walk up from cwd for a checkout containing BOTH marker files. Dev and
    tests only — production sets $SDLC_AGENTS_DIR explicitly."""
    for d in (Path.cwd(), *Path.cwd().parents):
        if all((d / m).is_file() for m in _ROOT_MARKERS):
            return d / "agents"
    return None


def _resolve_agents_dir(path: str | os.PathLike | None = None) -> Path:
    if os.environ.get(LEGACY_AGENTS_ENV):
        raise RegistryError(
            f"{LEGACY_AGENTS_ENV} was renamed to {AGENTS_DIR_ENV} and now names "
            f"a DIRECTORY (the registry is agents/<role>/, not one YAML file). "
            f"Unset {LEGACY_AGENTS_ENV} and set {AGENTS_DIR_ENV}."
        )
    if path is not None:
        return Path(path)
    env = os.environ.get(AGENTS_DIR_ENV)
    if env:
        return Path(env)
    found = _discover_agents_dir()
    if found is not None:
        return found
    raise RegistryError(
        f"cannot locate the agents registry. Tried: an explicit path argument; "
        f"${AGENTS_DIR_ENV}; and walking up from {Path.cwd()} for a directory "
        f"containing both pyproject.toml and agents/registry.yaml."
    )


def _parse(path: str | os.PathLike | None = None) -> dict[str, RoleConfig]:
    """Walk the registry directory into {role_name: RoleConfig}, UNVALIDATED.
    Private: callers go through load_registry, which validates."""
    root = _resolve_agents_dir(path)
    if not root.is_dir():
        raise RegistryError(f"agents registry is not a directory: {root}")

    reg = root / "registry.yaml"
    if not reg.is_file():
        raise RegistryError(f"missing {reg}: every registry declares its version")
    declared = yaml.safe_load(reg.read_text(encoding="utf-8")) or {}
    version = declared.get("version")
    if version != 1:
        raise RegistryError(f"unsupported registry version {version!r} in {reg}; expected 1")
    default_retries = _defaults_validation_retries(declared, reg)
    default_class = _defaults_queue_class(declared, reg)

    roles: dict[str, RoleConfig] = {}
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        roles[d.name] = _parse_role(d.name, d, default_retries, default_class)
    return roles


def _defaults_validation_retries(declared: dict, reg: Path) -> int | None:
    """FR-202: the optional `defaults:` block beside `version`. Returns the
    default validated-output retry count, or None when the block is absent
    (registries without it stay legal). Every rule here is fail-closed
    (VR-1): an unknown key is a default no site would ever read — silent
    dead config, the same hazard `_parse_role` rejects harness roles for —
    and an out-of-range count would quietly under- or over-retry every
    proposer at once."""
    defaults = declared.get("defaults")
    if defaults is None:
        return None
    if not isinstance(defaults, dict):
        raise RegistryError(
            f"{reg}: defaults must be a mapping of role-config defaults, "
            f"got {type(defaults).__name__}"
        )
    unknown = sorted(key for key in defaults if key not in ("validation_retries", "queue_class"))
    if unknown:
        raise RegistryError(
            f"{reg}: unknown key(s) in defaults: {', '.join(unknown)} — a "
            f"default no site reads is silent dead config. "
            f"Known keys: validation_retries, queue_class"
        )
    raw = defaults.get("validation_retries")
    if raw is None:
        return None
    # bool is an int subclass in Python; a YAML `true` is not a retry count.
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= 5:
        raise RegistryError(
            f"{reg}: defaults.validation_retries must be an int in 1..5, got {raw!r}"
        )
    return raw


def _defaults_queue_class(declared: dict, reg: Path) -> str | None:
    """027 T202 (FR-PLT-030): ``defaults.queue_class``, the queue class of every role's own
    activities (``agent__<agent>__<kind>``, the agent's Temporal name) unless a role's
    agent.yaml names another. None when the block or the key is absent: ``RoleConfig`` then
    carries its own default, which ``_check_role_class`` still judges. Fail-closed like the
    rest of this block: a class no role may run on would route every role's work onto a queue
    its credentials cannot poll."""
    defaults = declared.get("defaults")
    if not isinstance(defaults, dict):
        return None
    raw = defaults.get("queue_class")
    if raw is None:
        return None
    if not isinstance(raw, str) or raw not in {cls.value for cls in ROLE_CLASSES}:
        raise RegistryError(
            f"{reg}: defaults.queue_class must be one of "
            f"{', '.join(cls.value for cls in sorted(ROLE_CLASSES, key=lambda c: c.value))}, "
            f"got {raw!r}"
        )
    return raw


def _check_role_class(role: str, declared: str) -> QueueClass:
    """The class of a role's own activities: one of ``pools.ROLE_CLASSES`` or a ``RegistryError``.

    ADR-9: an agent-zone credential cannot schedule on a system-zone queue. ``kroker-memory`` is
    an activity class. So a role names ``kroker-llm``, ``kroker-repo-read`` or ``kroker-sandbox``.
    """
    try:
        cls = QueueClass(declared)
    except ValueError:
        cls = None
    if cls not in ROLE_CLASSES:
        reason = (
            "kroker-memory is an activity class, not a role's"
            if cls is QueueClass.MEMORY
            else "the system zone is polled by system credentials (ADR-9)"
        )
        raise RegistryError(
            f"role '{role}': queue_class {declared!r} is not one a role's own activities may run "
            f"on ({', '.join(sorted(c.value for c in ROLE_CLASSES))}); {reason}"
        )
    assert cls is not None  # narrowed by the membership test above
    return cls


def _parse_role(
    name: str, d: Path, default_retries: int | None = None, default_class: str | None = None
) -> RoleConfig:
    if name not in KNOWN_ROLES:
        raise RegistryError(
            f"unknown role directory '{name}' in {d.parent}: the directory name "
            f"is the role name, so this is a typo, not an extension point. "
            f"Known roles: {', '.join(sorted(KNOWN_ROLES))}"
        )
    f = d / "agent.yaml"
    if not f.is_file():
        raise RegistryError(f"role '{name}': missing {f}")
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise RegistryError(
            f"role '{name}': {f} must be a YAML mapping of keys to values, "
            f"got {type(data).__name__}"
        )
    declared = data.pop("role", None)
    if declared is not None and declared != name:
        raise RegistryError(
            f"role directory '{name}' contains an agent.yaml declaring role "
            f"'{declared}': the filename is the API and must agree with its "
            f"contents"
        )
    # S-rider (FR-202 follow-up, 2026-11-14): per-role files fail closed on
    # unknown keys, the same rule the defaults: block already applies. A
    # typo'd key (validation_retry vs validation_retries) would otherwise be
    # silently dropped by RoleConfig's extra=ignore and the role would run on
    # the default as if the config never existed — the silent-dead-config
    # outcome VR-1 rejects. Non-string keys (YAML allows `42: x`) are unknown
    # by construction and once crashed the splat below with a TypeError.
    known = set(RoleConfig.model_fields)
    surplus = sorted(str(key) for key in data if not isinstance(key, str) or key not in known)
    if surplus:
        raise RegistryError(
            f"role '{name}': unknown key(s) in {f.name}: {', '.join(surplus)} — "
            f"a typo'd key is silently dead config (the value never loads). "
            f"Known keys: {', '.join(sorted(known))}"
        )
    cfg = RoleConfig(**data)
    # 027 T202 (FR-PLT-030): the class of the role's own activities. Undeclared in the role's
    # file, it is the registry default (VR-1: None never survives parsing); declared or not, it is
    # judged here, so no registry with a class a role cannot run on escapes this module.
    if "queue_class" not in data and default_class is not None:
        cfg = cfg.model_copy(update={"queue_class": default_class})
    # A harness role builds no agent, so its class is never read (VR-1b, the rule
    # validation_retries gets below): an explicit declaration is silent dead config. The
    # registry default is materialized all the same and is simply unread.
    if cfg.kind == "harness" and "queue_class" in data:
        raise RegistryError(
            f"role '{name}' is kind=harness and declares queue_class, which would never be "
            f"read (harness roles run CLIs and build no agent): silent dead config"
        )
    _check_role_class(name, cfg.queue_class)
    # FR-202 (VR-1b): the knob is legal only on roles that emit validated
    # artifacts (proposer/research). A harness role runs a CLI and would
    # never read it — the same silent-dead-config rule as the unread files
    # checked below.
    if cfg.kind == "harness" and cfg.validation_retries is not None:
        raise RegistryError(
            f"role '{name}' is kind=harness and declares validation_retries, "
            f"which would never be read (harness roles run CLIs and emit no "
            f"validated artifacts): silent dead config"
        )
    # VR-1: None never survives parsing — materialize the registry default
    # (harness roles included; the value is simply unread there).
    if cfg.validation_retries is None:
        cfg = cfg.model_copy(update={"validation_retries": default_retries})
    instructions_file = d / "instructions.md"
    needs_prompt = cfg.kind != "harness"
    if needs_prompt:
        if not instructions_file.is_file():
            raise RegistryError(f"role '{name}': missing {instructions_file}")
        # read_text applies universal newlines, so a CRLF checkout still
        # hashes as LF (tests/test_prompt_migration.py pins this).
        text = instructions_file.read_text(encoding="utf-8")
        if not text.strip():
            raise RegistryError(
                f"role '{name}': {instructions_file} is empty — an empty system "
                f"prompt is a boot-time bug, not a runtime surprise"
            )
        cfg = cfg.model_copy(update={"instructions": text})
        if not (d / "agent.py").is_file():
            raise RegistryError(f"role '{name}': missing {d / 'agent.py'}")
        if cfg.kind == "research":
            tools_dir = d / "tools"
            if not tools_dir.is_dir():
                raise RegistryError(
                    f"role '{name}' is kind=research and must carry a tools/ "
                    f"directory (it is the only role that may): {tools_dir}"
                )
            tool_files = _validate_tool_files(name, tools_dir)
            cfg = cfg.model_copy(update={"tool_files": tool_files})
    elif instructions_file.exists() or (d / "agent.py").exists():
        raise RegistryError(
            f"role '{name}' is kind=harness and carries instructions.md or "
            f"agent.py, which would never be read: silent dead config"
        )
    return cfg


def load_registry(path: str | os.PathLike | None = None) -> dict[str, RoleConfig]:
    """Parse AND validate. No unvalidated registry escapes this module, so
    roles.py's import-time call fails with a RegistryError explaining the
    problem rather than a KeyError from whichever role it indexed first."""
    roles = _parse(path)
    validate_registry(roles)
    return roles


def effective_validation_retries(roles: Mapping[str, RoleConfig], role: str) -> int:
    """FR-202: the retry count a role's validated-output loop runs with.
    Post-_parse the field is materialized; the 1 fallback covers hand-built
    mappings (the graph fixtures' dict-built registries) whose RoleConfigs
    still carry None."""
    cfg = roles[role]
    return cfg.validation_retries if cfg.validation_retries is not None else 1


# Roles whose verdict gates a run; each must run different weights than `dev`.
JUDGE_ROLES: tuple[str, ...] = ("reviewer", "deep_review", "qa", "merge_verdict")


def check_adr6_families(role_models: dict[str, str]) -> None:
    """The ADR-6 anti-collusion invariant over a resolved role->model map
    (amended 2026-11-11): every judge present (JUDGE_ROLES) must run a
    different MODEL ID than `dev`. Compared by id, not provider prefix --
    the shipped registry once ran glm-5.3 behind `zai-coding-plan/` for `dev`
    and `zai:` for the reviewer, which a prefix check passes. This
    decorrelates weights, not vendor. `dev` and `reviewer` are required;
    the other judges are checked when present. Single implementation reused
    at boot (validate_registry) and per run (validate_run_roles)."""
    dev = role_models.get("dev")
    if dev is None or role_models.get("reviewer") is None:
        raise RegistryError("ADR-6 check requires both 'dev' and 'reviewer' models")
    for judge in JUDGE_ROLES:
        model = role_models.get(judge)
        if model is not None and model_id(model) == model_id(dev):
            raise RegistryError(
                f"ADR-6 violation: {judge} model '{model}' is the same model as "
                f"'dev' ('{dev}') -- a judge must not run the weights it judges"
            )


def check_adversary_model(role_models: dict[str, str]) -> None:
    """The adversary must not BE either model it is decorrelating from.

    Deliberately by model id, not family: the shipped registry runs `dev`
    and `reviewer` at the same vendor behind two prefixes (pre-005 that was
    the same glm-5.2 behind `zai-coding-plan/` and `anthropic:`; since 005
    it is glm-5.2 behind `zai-coding-plan/` and glm-5.3 behind `zai:` --
    ids differ by string, families differ by prefix), so a family check
    here would wave through a second copy of the reviewer in the shapes
    where the two coincide. (The dev/reviewer pairing, spec OQ-A4, is now id-based too: see
    check_adr6_families, amended 2026-11-11.) No-op when the optional role
    is absent.
    """
    adv = role_models.get("adversary")
    if adv is None:
        return
    for other in ("dev", "reviewer"):
        peer = role_models.get(other)
        if peer is not None and model_id(adv) == model_id(peer):
            raise RegistryError(
                f"ADR-6 violation: adversary model '{adv}' is the same model "
                f"as '{other}' ('{peer}') -- a second opinion from the same "
                f"weights is not a second opinion"
            )


def validate_run_roles(role_models: dict[str, str]) -> None:
    """Per-run ADR-6 enforcement at a boundary that constructs a non-default
    role→model map (benchmark arm, CLI --role-model). Registry-structural
    checks (harness inequality, research provider) stay at boot; this guards
    only what a per-run override can break: model-family inequality."""
    check_adr6_families(role_models)
    check_adversary_model(role_models)


def validate_registry(roles: dict[str, RoleConfig]) -> None:
    """Fail closed on any structural violation.

    Checks run in this order deliberately: a missing role is reported as
    itself, before any downstream check trips over its absence.

    The ADR-6 invariant is model-family inequality between the reviewer and
    'dev' — the role feature.py:434 resolves to actually write code. (It is
    NOT harness inequality; that clause applies only to the optional
    deep-review harness reviewer tier.)
    """
    missing = sorted(REQUIRED_ROLES - set(roles))
    if missing:
        raise RegistryError(f"registry is missing required role(s): {', '.join(missing)}")
    for name in ("dev", "reviewer"):
        if roles[name].model is None:
            raise RegistryError(f"role '{name}' must declare a model")
    dev, rev = roles["dev"], roles["reviewer"]
    assert dev.model is not None and rev.model is not None
    role_models: dict[str, str] = {"dev": dev.model, "reviewer": rev.model}
    for judge in JUDGE_ROLES[1:]:
        if judge in roles:
            judge_model = roles[judge].model
            if judge_model is None:
                raise RegistryError(f"role '{judge}' must declare a model")
            role_models[judge] = judge_model
    check_adr6_families(role_models)
    check_adversary_model({n: c.model for n, c in roles.items() if c.model is not None})
    if rev.kind == "harness" and rev.harness is not None and rev.harness == dev.harness:
        raise RegistryError(
            "deep-review harness reviewer must use a different harness than the developer"
        )
    for name, cfg in roles.items():
        if cfg.kind != "research":
            continue
        if cfg.provider is None:
            raise RegistryError(
                f"role '{name}' is kind=research and must name a provider "
                f"(tavily, exa, or fake); ADR-6 does not apply — it reviews "
                f"nothing"
            )
        if cfg.provider == "tavily" and not os.environ.get("TAVILY_API_KEY"):
            raise RegistryError(
                f"role '{name}' declares provider: tavily but TAVILY_API_KEY is "
                f"not set — fail closed. Use provider: fake for CI/offline."
            )
        if cfg.provider == "exa" and not os.environ.get("EXA_API_KEY"):
            raise RegistryError(
                f"role '{name}' declares provider: exa but EXA_API_KEY is "
                f"not set — fail closed. Use provider: fake for CI/offline."
            )
    _validate_pipeline_mirror(roles)


def _validate_pipeline_mirror(roles: dict[str, RoleConfig]) -> None:
    """the agents/ registry is authoritative; PipelineConfig.roles is a
    purity-mandated mirror of its harness roles (see the note on
    PipelineConfig.roles). Drift between them is what let ADR-6 validate a
    role that never ran, so it fails the worker at boot.

    The mirror is DELIBERATE and spans the crew knobs too (layout,
    lead_harness): when a registry role opts into a crew, PipelineConfig.
    roles' default must be changed in the same commit (spec §5 layer 1)."""
    from ..core.models import PipelineConfig

    # module scope via models -> ...
    default_roles = PipelineConfig().roles
    if set(default_roles) != HARNESS_ROLES:
        raise RegistryError(
            f"PipelineConfig.roles must mirror exactly the harness roles "
            f"{sorted(HARNESS_ROLES)}; it has {sorted(default_roles)}"
        )
    for name in sorted(HARNESS_ROLES):
        reg, dflt = roles[name], default_roles[name]
        if (reg.kind, reg.harness, reg.model, reg.layout, reg.lead_harness) != (
            dflt.kind,
            dflt.harness,
            dflt.model,
            dflt.layout,
            dflt.lead_harness,
        ):
            raise RegistryError(
                f"PipelineConfig.roles['{name}'] does not mirror the agents/ "
                f"registry (change one, change both, in the same commit): "
                f"registry has (kind={reg.kind}, harness={reg.harness}, "
                f"model={reg.model}, layout={reg.layout}, "
                f"lead_harness={reg.lead_harness}); PipelineConfig default "
                f"has (kind={dflt.kind}, harness={dflt.harness}, "
                f"model={dflt.model}, layout={dflt.layout}, "
                f"lead_harness={dflt.lead_harness})"
            )


def _load_build(name: str, d: Path):
    """Import agents/<role>/agent.py by PATH under a private module name, so
    no `agents` package is created and nothing resolves against the code
    package src/sdlc/agents/."""
    f = d / "agent.py"
    spec = importlib.util.spec_from_file_location(f"_sdlc_agent_{name}", f)
    if spec is None or spec.loader is None:
        raise RegistryError(f"role '{name}': cannot load {f}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise RegistryError(f"role '{name}': {f} failed to import: {exc}") from exc
    build = getattr(module, "build", None)
    if not callable(build):
        raise RegistryError(
            f"role '{name}': {f} defines no callable build(model, instructions, model_settings)"
        )
    return build


def _validate_tool_files(role: str, tools_dir: Path) -> list[str]:
    """Structurally validate each tools/*.py WITHOUT importing it: exactly one
    top-level function whose name == the filename stem, with every parameter and
    the return fully annotated. Returns absolute paths. Import happens later, in
    build_agents, only after the whole registry has validated."""
    import ast

    paths: list[str] = []
    for f in sorted(tools_dir.glob("*.py")):
        if f.name == "__init__.py":
            continue
        stem = f.stem
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        funcs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        if not any(fn.name == stem for fn in funcs):
            raise RegistryError(
                f"role '{role}': tool file {f.name} defines no function named "
                f"'{stem}' — the filename is the API (mismatch)"
            )
        fn = next(fn for fn in funcs if fn.name == stem)
        args = fn.args
        params = [*args.posonlyargs, *args.args, *args.kwonlyargs]
        unannotated = [a.arg for a in params if a.annotation is None]
        if unannotated or fn.returns is None:
            raise RegistryError(
                f"role '{role}': tool '{stem}' has an unannotated signature "
                f"(params={unannotated}, return_annotated={fn.returns is not None})"
                f" — tool signatures must be fully typed"
            )
        paths.append(str(f.resolve()))
    if not paths:
        raise RegistryError(
            f"role '{role}': tools/ is empty — a research role with no tools cannot fetch anything"
        )
    return paths


def _verify_durability(name: str, agent: Any, expected: Any) -> None:
    """003 fail-closed checks (contracts/loader-build-contract.md): a role
    whose build() does not attach the factory-supplied durability — or swaps
    in one that is weaker, heartbeating, or mis-named — fails registry load
    with an error naming the role.

    All temporal imports are lazy: this module must stay importable by the
    eval path without paying for pydantic_ai's temporal extra (E-82).

    `expected` is the capability instance the loader handed to build() for
    this role; `agent`'s BOUND capability is compared against it. Non-
    pydantic-ai agents (no `root_capability`, the Phase-2 contract-test stub
    pattern) skip verification: they cannot run in a workflow, so there is
    nothing to fail closed on, and from_agent cannot walk them.
    """
    from pydantic_ai.durable_exec.temporal import TemporalDurability
    from pydantic_ai.exceptions import UserError
    from temporalio.common import RetryPolicy

    if not hasattr(agent, "root_capability"):
        return
    try:
        bound = TemporalDurability.from_agent(agent)
    except UserError as exc:
        raise RegistryError(
            f"role '{name}': {exc} Only the loader's durability_factory may "
            f"supply TemporalDurability; forward it, never add a second one."
        ) from exc
    if bound is None:
        raise RegistryError(
            f"role '{name}': its build() dropped the durability capability. "
            f"Forward the passed capabilities to Agent(...) verbatim "
            f"(FR-003: a role that fails to attach durability fails load)."
        )
    if bound.name != agent.name:
        raise RegistryError(
            f"role '{name}': durability is bound as '{bound.name}' but the "
            f"agent is named '{agent.name}' — activity names must derive from "
            f"the agent name (FR-002)."
        )
    bound_config = bound.activity_config
    expected_config = expected.activity_config
    if bound_config.get("start_to_close_timeout") > expected_config.get("start_to_close_timeout"):
        raise RegistryError(
            f"role '{name}': bound durability start_to_close_timeout "
            f"{bound_config.get('start_to_close_timeout')} is weaker than the "
            f"factory's {expected_config.get('start_to_close_timeout')} "
            f"(FR-004/FR-013: bounded activity config is not negotiable)."
        )
    bound_attempts = (bound_config.get("retry_policy") or RetryPolicy()).maximum_attempts
    expected_attempts = (expected_config.get("retry_policy") or RetryPolicy()).maximum_attempts
    if bound_attempts > expected_attempts:
        raise RegistryError(
            f"role '{name}': bound durability maximum_attempts {bound_attempts} "
            f"is weaker than the factory's {expected_attempts} (FR-013: no "
            f"unbounded-ward drift from the registry's retry bound)."
        )
    # The effective model-request config is private on the installed 2.51
    # capability and the ONLY surface that reflects the merged heartbeat
    # default (30s unless overridden). FR-019: strict neutrality requires
    # heartbeat_timeout none on model activities.
    heartbeat = bound._model_activity_config.get("heartbeat_timeout")  # noqa: SLF001
    if heartbeat is not None:
        raise RegistryError(
            f"role '{name}': bound durability leaves the model-request "
            f"heartbeat_timeout at {heartbeat}; the registry contract "
            f"requires None (FR-019 strict neutrality)."
        )


def build_agents(
    roles: dict[str, RoleConfig],
    model_settings,
    durability_factory: Callable[[], Any] | None = None,
    agents_dir: str | os.PathLike | None = None,
) -> dict[str, Agent]:
    """Construct every proposer role's Agent from its own agent.py.

    MUST be called only AFTER load_registry() has returned: validation precedes
    import (see the module docstring). Keyed by ROLE name — an agent's own
    .name is its Temporal activity name and is NOT derived from the role
    ('qa' -> qa_analyst_agent, 'devops_planner' -> devops_agent).

    model_settings is a parameter rather than an import from roles.py: roles.py
    imports this function, so importing back would be a cycle that only works
    by definition order.

    durability_factory (003, contracts/loader-build-contract.md): a
    zero-argument callable returning a FRESH capability instance per role,
    which build_agents hands to each asset's build() as
    capabilities=[instance, single_retry_layer(), payload_guard()] —
    007 attaches the proposer payload guard beside the resolver. None
    (the default) is the loader-only/eval path: build_agents passes
    capabilities=[route_layer()] — the 005 T010 URL-only resolver, fresh
    per role, so a bare ``zai:`` model string reaches the coding endpoint
    there too; no durability, SDK retries untouched, no guard (the eval
    path never runs in a workflow).

    agents_dir is a parameter rather than a re-resolution: the caller knows
    which tree it loaded, and re-resolving would import agent.py from the
    shipped registry while validating a different one.
    """
    root = Path(agents_dir) if agents_dir is not None else _resolve_agents_dir(None)
    agents: dict[str, Agent] = {}
    seen: dict[str, str] = {}
    for name, cfg in roles.items():
        if cfg.kind == "harness":
            continue
        build = _load_build(name, root / name)
        dur: Any = None
        build_kwargs: dict[str, Any] = {}
        if durability_factory is not None:
            # Fresh instance per role: one capability binds to one agent, and
            # a shared instance would silently bind two Temporal durability
            # sets to one configuration object.
            dur = durability_factory()
            # 004 T012: beside durability, the single-retry resolver — also
            # fresh per agent. 007 T005: and the proposer payload guard,
            # fresh per agent like the resolver, so every workflow-scheduled
            # model request of every durable agent is measured before it is
            # scheduled (worker boot refuses an unguarded one). Imported
            # HERE, lazily: payload_guard imports temporalio, and this module
            # must stay import-light for the graph-validation subprocess and
            # the calibration import check (roles.py, already temporal-heavy,
            # imports it at module level).
            from .payload_guard import payload_guard

            build_kwargs["capabilities"] = [dur, single_retry_layer(), payload_guard()]
        else:
            # 005 T010: the loader-only/eval path routes too — a URL-only
            # resolver, fresh per role (contract C4/C7): no durability, and
            # the SDK retry count keeps its default.
            build_kwargs["capabilities"] = [route_layer()]
        try:
            if cfg.kind == "research":
                # Research build takes its tool paths and provider name too.
                # Tool modules are imported HERE — after the whole registry
                # validated (validation precedes import; registry spec
                # finding 3).
                agent = build(
                    cfg.model,
                    cfg.instructions,
                    model_settings,
                    cfg.tool_files,
                    cfg.provider,
                    **build_kwargs,
                )
            else:
                agent = build(cfg.model, cfg.instructions, model_settings, **build_kwargs)
        except Exception as exc:
            if durability_factory is None:
                raise
            # pydantic-ai 2.61 rejects a second durable-execution engine while
            # constructing the Agent (before from_agent could); same fail-closed
            # RegistryError as _verify_durability, naming the role.
            from pydantic_ai.exceptions import UserError

            if isinstance(exc, UserError):
                raise RegistryError(
                    f"role '{name}': {exc} Only the loader's durability_factory may "
                    f"supply TemporalDurability; forward it, never add a second one."
                ) from exc
            if not isinstance(exc, TypeError):
                raise
            # A pre-003 build signature rejects the capabilities keyword: the
            # contract fails this closed as a registry error naming the role,
            # not a bare TypeError from the call site.
            raise RegistryError(
                f"role '{name}': its build() does not accept the keyword-only "
                f"`capabilities` argument ({exc}); the registry contract "
                f"requires every asset to forward it (FR-003)."
            ) from exc
        if dur is not None:
            _verify_durability(name, agent, dur)
        if agent.name in seen:
            raise RegistryError(
                f"roles '{seen[agent.name]}' and '{name}' both build an agent "
                f"named '{agent.name}': colliding Temporal activity names"
            )
        seen[agent.name] = name
        agents[name] = agent
    return agents
