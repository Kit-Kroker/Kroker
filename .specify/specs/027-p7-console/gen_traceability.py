"""Generate traceability.md: every FR -> scenarios or the check that verifies it."""

import pathlib
import re
import sys

D = pathlib.Path(sys.argv[1])
FILES = [
    "spec.md",
    "spec-identity.md",
    "spec-decisions.md",
    "spec-work.md",
    "spec-factory.md",
    "spec-agents.md",
    "spec-platform.md",
]

T = {
    # spec.md
    "FR-X-001": "AS-EXIT1-01, AS-EXIT1-02, AS-HOME-01, AS-CHT-02",
    "FR-X-002": "AS-EXIT1-03, AS-EXIT1-04, AS-EXIT1-05, AS-DEC-01, AS-DEC-04, AS-DEC-07",
    "FR-X-003": "AS-EXIT2-03, AS-FAC-04, AS-FAC-11",
    "FR-X-004": "AS-FAC-06, AS-FAC-07, AS-AUT-01, AS-SWM-05",
    "FR-X-005": "AS-FAC-10, AS-SWM-01",
    "FR-X-006": "AS-ID-02, AS-SH-01, AS-CHT-04",
    "FR-X-007": "AS-EXIT1-03, AS-SH-02, AS-WRK-03",
    "FR-X-008": "AS-EXIT4-05, AS-WRK-05, AS-HOME-02",
    "FR-X-009": (
        "AS-LAB-01, AS-LAB-05, AS-DEC-05; Component(FE): rule-15 test on every screen (SC-006)"
    ),
    "FR-X-010": "AS-EXIT2-05, AS-EXIT4-02; Component(FE): principal avatar clause contract",
    "FR-X-011": (
        "Component(FE): trust-zone frame on the swarm view, Brain, Lab (FR-SWM-031); AS-DEC-12"
    ),
    "FR-X-012": "Component(FE): toast durations and wording per write",
    "FR-X-013": (
        "Component(FE): shortcut rendering per platform; Inspect: no reserved combination in the "
        "keymap"
    ),
    "FR-X-014": "AS-ID-15, AS-ID-16, AS-ID-17",
    "FR-X-015": "AS-ID-15; Inspect: capability list has no flag for a never-paid feature",
    "FR-X-016": "Lint: kroker/open-enum; Component(FE): unknown-value chip",
    "FR-X-017": "Lint: kroker/content-class; AS-HYB-04",
    "FR-X-018": "AS-RD-02; Inspect: no synthetic constant in screen code (FE review)",
    "FR-EXIT-001": "AS-EXIT1-01…08, AS-EXIT2-01…06, AS-EXIT3-01…03, AS-EXIT4-01…06",
    "FR-EXIT-002": "AS-HYB-01, AS-HYB-02, AS-HYB-03, AS-HYB-04",
    "FR-EXIT-003": "QA-1 and QA-6: scenario → test map, every decision.md §19 exit clause mapped",
    # identity
    "FR-ID-001": "AS-ID-01, AS-ID-04; Test(BE): no token in page scripts, CSRF required on writes",
    "FR-ID-002": "AS-ID-06",
    "FR-ID-003": "AS-ID-05",
    "FR-ID-004": "AS-ID-01; QA-2: anonymous column of the permission test",
    "FR-ID-005": "AS-ID-03",
    "FR-ID-006": "AS-CLI-02",
    "FR-ID-010": "AS-ID-07",
    "FR-ID-011": "AS-ID-02; Contract: every listed object carries `project_id`",
    "FR-ID-012": "AS-ID-08; Lint: kroker/open-enum on the role enum",
    "FR-ID-013": "AS-ID-09",
    "FR-ID-014": "AS-ID-08",
    "FR-ID-015": "AS-DEC-03",
    "FR-ID-016": 'Test(BE): start without project refused; QA-3: Owner-only "No project" bucket',
    "FR-ID-020": "AS-ID-10",
    "FR-ID-021": "AS-ID-08, AS-ID-10",
    "FR-ID-022": "AS-ID-11",
    "FR-ID-023": 'Test(BE): unheld-role flag; spec Edge case "last holder leaves"',
    "FR-ID-024": "AS-ID-10, AS-ID-20",
    "FR-ID-030": "Lint: kroker/permission-required; QA-2 permission test",
    "FR-ID-031": "QA-2: generated matrix test against api/permissions.yaml (SC-003)",
    "FR-ID-032": "AS-EXIT1-07, AS-DEC-05, AS-LAB-05",
    "FR-ID-033": "AS-ID-12, AS-ID-13",
    "FR-ID-034": "AS-DEC-06",
    "FR-ID-035": "AS-CHT-04",
    "FR-ID-040": "AS-ID-15, AS-ID-17",
    "FR-ID-041": "AS-ID-15, AS-ID-19",
    "FR-ID-042": "AS-ID-18",
    "FR-ID-043": 'Component(FE): Community renders "Instance settings", no Company/team pages',
    "FR-ID-044": "AS-ID-19",
    "FR-ID-050": "Test(BE)+Component(FE): theme and pins persist across two sessions",
    "FR-ID-051": "AS-ID-12, AS-ID-14",
    "FR-ID-052": "Inspect: My agents lists tokens only; Connected agents lists sessions (AS-GW-01)",
    "FR-ID-060": "Component(FE): People directory renders members with title and projects",
    "FR-ID-061": "QA-5: heartbeat age shown matches the ingest heartbeat; no synthetic value",
    "FR-ID-070": "AS-ID-20, AS-ID-21",
    "FR-ID-071": (
        "Test(BE): a Brain revert by a person writes a control-plane audit entry without class A"
    ),
    "FR-ID-072": "AS-ID-20",
    # decisions
    "FR-DEC-001": "AS-DEC-01, AS-DEC-03",
    "FR-DEC-002": "AS-DEC-01, AS-EXIT1-03",
    "FR-DEC-003": "AS-DEC-05, AS-DEC-06, AS-DEC-07, AS-ID-13",
    "FR-DEC-004": "AS-DEC-02, AS-EXIT1-07",
    "FR-DEC-005": (
        "Contract: decision ids decode to (run, pending key); Inspect: no decision table in "
        "control.sql"
    ),
    "FR-DEC-006": "AS-DEC-04, AS-EXIT1-04",
    "FR-DEC-007": 'Test(BE): stale version → 409 `decision_stale`; spec Edge case "run cancelled"',
    "FR-DEC-008": "AS-EXIT1-06",
    "FR-DEC-009": "AS-DEC-11, AS-GW-08",
    "FR-DEC-010": "Contract: required `guidance` on revise and `text` on clarify answers",
    "FR-DEC-011": "AS-DEC-07, AS-EXIT1-04",
    "FR-DEC-012": "AS-DEC-09",
    "FR-DEC-013": "Test(BE): unheld role → open with Owner alert",
    "FR-DEC-014": "AS-EXIT2-02, AS-EXIT2-03; Test(BE): button publish closes `factory.measured`",
    "FR-DEC-015": "AS-DEC-10, AS-DEC-11",
    "FR-DEC-020": "AS-DEC-08",
    "FR-DEC-021": "Lint: kroker/content-class on lead and facts",
    "FR-DEC-022": "AS-DEC-08 (one example per kind, T048)",
    "FR-DEC-023": "AS-DEC-12",
    "FR-DEC-030": "Component(FE): Inbox panes, tabs, empty state",
    "FR-DEC-031": "AS-DEC-01; Test(BE): badge count = For me count",
    "FR-DEC-032": "AS-SH-01",
    "FR-DEC-040": "AS-DEC-13",
    "FR-DEC-041": "AS-DEC-13",
    "FR-DEC-042": "Contract: proposal schema holds exactly one change",
    "FR-DEC-043": "AS-DEC-14, AS-DEC-15",
    "FR-DEC-044": "AS-ID-16 (capability off → absent)",
    "FR-DEC-045": (
        "AS-DEC-13; Contract: ingest `published_postProposal` bounds each text to 4,000 "
        "characters (lint + example)"
    ),
    # work
    "FR-SH-001": "AS-SH-01, AS-SH-04",
    "FR-SH-002": "AS-SH-01",
    "FR-SH-003": "AS-SH-02",
    "FR-SH-004": "Component(FE): dot per outcome incl. escalated and unknown",
    "FR-SH-005": "AS-SH-03",
    "FR-SH-006": "Component(FE): toast clause (FR-X-012)",
    "FR-SH-007": "AS-PAR-01",
    "FR-SH-008": "AS-SH-04",
    "FR-HOME-001": "AS-EXIT1-03 (Home lists); Component(FE): empty states",
    "FR-HOME-002": "AS-HOME-02",
    "FR-HOME-003": "AS-HOME-01, AS-HOME-02",
    "FR-HOME-004": "AS-HOME-01",
    "FR-CHT-001": "AS-EXIT1-01",
    "FR-CHT-002": "AS-EXIT1-01, AS-DEC-13",
    "FR-CHT-003": "AS-EXIT1-02, AS-CHT-03",
    "FR-CHT-004": "AS-CHT-01",
    "FR-CHT-005": "AS-CHT-02",
    "FR-CHT-006": "AS-DEC-08",
    "FR-CHT-007": "AS-CHT-05",
    "FR-CHT-008": "Component(FE): right panel with and without a run",
    "FR-CHT-009": "AS-CHT-04",
    "FR-CHT-010": 'Component(FE): chat dock opens with Mod+J and "Open full"',
    "FR-CHT-011": "Lint: kroker/content-class on message text",
    "FR-CHT-012": (
        "Test(BE): ingest refuses a message over 4,000 characters; Inspect: assistant posts link "
        "artifacts by reference; AS-CHT-05"
    ),
    "FR-WRK-001": "AS-WRK-03; Contract: one `/runs` resource (CR-01)",
    "FR-WRK-002": "AS-EXIT1-02, AS-EXIT3-02",
    "FR-WRK-003": "AS-WRK-04, AS-WRK-06, AS-WRK-07",
    "FR-WRK-004": "AS-WRK-05",
    "FR-WRK-005": "AS-WRK-03",
    "FR-WRK-006": 'Contract: cost is `amount | unpriced`; Component(FE): "unpriced" label',
    "FR-WRK-007": "AS-HOME-02",
    "FR-WRK-008": "AS-WRK-07",
    "FR-WRK-010": "AS-WRK-01, AS-WRK-02",
    "FR-WRK-011": "AS-WRK-01",
    "FR-WRK-012": "AS-EXIT4-01",
    "FR-WRK-013": "Lint: kroker/starts-work-idempotency; QA-2 replayed key",
    "FR-WRK-014": "AS-WRK-01 [Q1]",
    "FR-WRK-015": "Contract: triage hold = decision `triage.hold` on a run",
    "FR-RUN-001": "AS-RUN-01",
    "FR-RUN-002": "AS-RUN-04",
    "FR-RUN-003": "AS-RUN-01",
    "FR-RUN-004": "Component(FE): divergence marker",
    "FR-RUN-010": "AS-RUN-02",
    "FR-RUN-011": "AS-RUN-02, AS-RUN-03",
    "FR-RUN-012": "AS-DEC-10",
    "FR-RUN-020": "AS-RUN-05",
    "FR-RUN-021": "AS-RUN-06, AS-RUN-07",
    "FR-RUN-022": "AS-CLI-01",
    "FR-RD-001": "AS-RD-01",
    "FR-RD-002": "AS-RD-01",
    "FR-RD-010": "AS-RD-02",
    "FR-RD-011": "AS-RD-03",
    "FR-RD-012": "AS-RD-02",
    "FR-RD-013": "Component(FE): label and two inputs",
    "FR-RD-014": "AS-RD-02; Inspect: no metrics table in control.sql",
    "FR-RT-001": "AS-RT-01; Contract: `EventHint` carries ids only (test_hints)",
    "FR-RT-002": "AS-ID-02, AS-CHT-04",
    "FR-RT-003": "AS-RT-02",
    "FR-RT-004": "Component(FE): optimistic update reconciled on refetch",
    "FR-CLI-001": "AS-CLI-01, AS-EXIT1-08",
    "FR-CLI-002": "AS-CLI-01; Test(BE): MCP verbs call the API client",
    "FR-CLI-003": (
        "Inspect: the plan's named list of internal tools; Test(BE): a CLI benchmark start is "
        "audited with the person and runs as the Kroker principal"
    ),
    "FR-PAR-001": "AS-PAR-01; Check: parity coverage (T019)",
    # factory
    "FR-FAC-001": "AS-FAC-02",
    "FR-FAC-002": "AS-FAC-11; Contract: `GraphStart` carries graph by value with sha",
    "FR-FAC-003": 'Test(BE): stale draft write → 412; spec Edge case "two people edit"',
    "FR-FAC-004": "AS-EXIT2-02",
    "FR-FAC-005": "AS-EXIT2-03, AS-EXIT2-04",
    "FR-FAC-006": "AS-FAC-04",
    "FR-FAC-007": "AS-FAC-02",
    "FR-FAC-008": "AS-FAC-02",
    "FR-FAC-010": "Component(FE): top bar; Inspect: usage line absent without data",
    "FR-FAC-011": "AS-FAC-01",
    "FR-FAC-012": "AS-EXIT2-01 [Q1]",
    "FR-FAC-013": "AS-FAC-01; Component(FE): step panel",
    "FR-FAC-014": "AS-FAC-03",
    "FR-FAC-015": "Test(BE): one revise past `max_traversals` ends escalated",
    "FR-FAC-020": "AS-FAC-05",
    "FR-FAC-021": "AS-FAC-04, AS-PAR-01",
    "FR-FAC-030": "AS-FAC-06",
    "FR-FAC-031": "Contract: custom role is config-only (agent schema has no code field)",
    "FR-FAC-032": "AS-FAC-07, AS-FAC-08",
    "FR-FAC-033": "AS-FAC-06",
    "FR-AGD-001": "Component(FE): agent list groups and dots",
    "FR-AGD-002": "Component(FE): agent page header and draft bar",
    "FR-AGD-003": "AS-FAC-09",
    "FR-AGD-004": "AS-FAC-09",
    "FR-AGD-005": "AS-FAC-11",
    "FR-AGD-006": "AS-FAC-12; Test(BE): rule set refusals",
    "FR-AGD-007": "AS-FAC-12",
    "FR-AGD-008": "AS-EXIT2-03 (agent variant in QA-3)",
    "FR-HRN-001": "AS-FAC-13",
    "FR-HRN-002": "AS-FAC-13, AS-FAC-14",
    "FR-HRN-003": "AS-FAC-14",
    "FR-BLD-001": "AS-FAC-06, AS-FAC-15",
    "FR-BLD-002": "Component(FE): type chips per phase",
    "FR-BLD-003": "AS-FAC-15",
    "FR-BLD-004": "AS-FAC-10, AS-FAC-15",
    "FR-BLD-005": "AS-FAC-16",
    "FR-AUT-001": "AS-EXIT3-01, AS-AUT-01",
    "FR-AUT-002": "AS-EXIT3-01, AS-AUT-04, AS-DEC-06",
    "FR-AUT-003": "AS-EXIT3-02, AS-AUT-02",
    "FR-AUT-004": "AS-AUT-01, AS-AUT-04",
    "FR-AUT-005": "AS-AUT-03",
    "FR-AUT-006": "Component(FE): From Kroker views; Test(BE): triage route override",
    "FR-AUT-007": "AS-EXIT3-03, AS-AUT-02",
    "FR-CON-001": "AS-CON-01, AS-CON-02",
    "FR-CON-002": "AS-CON-01",
    "FR-CON-003": "AS-CON-01",
    "FR-CON-004": "AS-CON-02",
    "FR-CON-005": "AS-CON-03",
    "FR-CON-006": "AS-CON-03",
    "FR-CON-010": "AS-CON-04",
    "FR-CON-011": "AS-CON-04",
    "FR-CON-012": "AS-FAC-10",
    "FR-CON-013": "Component(FE): budgets used / cap; Test(BE): budget gate to Owner",
    # agents
    "FR-GW-001": "AS-GW-01, AS-GW-07",
    "FR-GW-002": "AS-GW-02, AS-GW-06",
    "FR-GW-003": "AS-GW-06",
    "FR-GW-004": "AS-GW-03, AS-CON-03",
    "FR-GW-005": "QA-4 secret canary",
    "FR-GW-006": "AS-GW-03",
    "FR-GW-007": "AS-SWM-02",
    "FR-GW-008": "AS-GW-04",
    "FR-GW-009": "AS-GW-05",
    "FR-GW-010": "AS-SWM-04",
    "FR-GW-011": "AS-GW-08",
    "FR-GW-012": "AS-SWM-08",
    "FR-GW-013": "AS-DEC-05; Inspect: no decision tool in roles.yaml",
    "FR-GW-015": "AS-GW-01, AS-GW-04",
    "FR-GW-016": "AS-GW-01",
    "FR-GW-017": "AS-GW-04",
    "FR-GW-020": "AS-GW-05",
    "FR-GW-021": "AS-GW-05",
    "FR-BRN-001": "AS-BRN-01",
    "FR-BRN-002": "AS-BRN-06",
    "FR-BRN-003": "AS-BRN-01; Test(BE): person write audited (FR-ID-071)",
    "FR-BRN-004": "AS-BRN-01, AS-BRN-02",
    "FR-BRN-005": "AS-BRN-03",
    "FR-BRN-006": "AS-BRN-04",
    "FR-BRN-007": "AS-GW-06; Inspect: no score field in Brain schemas",
    "FR-BRN-008": "AS-SWM-04",
    "FR-BRN-009": "AS-GW-05, AS-BRN-05",
    "FR-BRN-010": "AS-BRN-07",
    "FR-BRN-011": "Test(BE): compaction keeps referenced versions",
    "FR-BRN-012": "Component(FE): author filter on history and Recent edits",
    "FR-BRN-013": "AS-BRN-03",
    "FR-BRN-014": "AS-BRN-05",
    "FR-BRN-020": "Component(FE)+Test(BE): Recall rows per run [Q3]",
    "FR-BRN-021": (
        "QA-4 secret canary in retains; Test(BE): recall snapshot unchanged after a Brain edit"
    ),
    "FR-SWM-001": "AS-EXIT4-01",
    "FR-SWM-002": "AS-EXIT4-01; Contract: roster entry = (role, agent definition)",
    "FR-SWM-003": "AS-SWM-01",
    "FR-SWM-004": "AS-SWM-05",
    "FR-SWM-005": "AS-EXIT4-01",
    "FR-SWM-006": 'AS-SWM-02; spec Edge case "two sessions race"',
    "FR-SWM-007": "AS-SWM-02",
    "FR-SWM-008": "AS-EXIT4-03 [Q2]",
    "FR-SWM-009": "AS-SWM-03",
    "FR-SWM-010": "AS-EXIT4-03, AS-EXIT4-04",
    "FR-SWM-011": "AS-EXIT4-04",
    "FR-SWM-012": "AS-SWM-07, AS-EXIT4-05",
    "FR-SWM-013": "AS-SWM-06",
    "FR-SWM-014": "Test(BE): bound reached during verification writes the verdict",
    "FR-SWM-015": "Test(BE): concurrent dispatch never exceeds the budget cap",
    "FR-SWM-016": "AS-SWM-04",
    "FR-SWM-017": "AS-SWM-04",
    "FR-SWM-018": "QA-3: steer one agent and the whole swarm; logged in Activity",
    "FR-SWM-019": "QA-5: a swarm at max claims with steers and reverts completes",
    "FR-SWM-020": "AS-EXIT4-06",
    "FR-SWM-030": "AS-EXIT4-01; Component(FE): bound tiles at 85%",
    "FR-SWM-031": "AS-EXIT4-04",
    "FR-SWM-032": "AS-EXIT4-02",
    "FR-SWM-033": "AS-EXIT4-05, AS-SWM-04",
    "FR-SWM-034": "AS-SWM-02, AS-SWM-04",
    "FR-SWM-035": "AS-EXIT4-04",
    "FR-SWM-036": "Component(FE): read-only except three controls",
    "FR-SWM-037": "AS-WRK-05",
    "FR-LAB-001": "AS-LAB-01",
    "FR-LAB-002": "AS-EXIT2-05, AS-LAB-04",
    "FR-LAB-003": "AS-LAB-05",
    "FR-LAB-004": "AS-LAB-02",
    "FR-LAB-005": "QA-4: evaluator sandbox has no network",
    "FR-LAB-006": "AS-LAB-04, AS-LAB-06",
    "FR-LAB-007": "AS-LAB-04",
    "FR-LAB-008": "AS-EXIT2-06",
    "FR-LAB-010": "AS-EXIT2-05, AS-LAB-01",
    "FR-LAB-011": "AS-LAB-03",
    "FR-LAB-012": "AS-LAB-06",
    "FR-LAB-013": "AS-BRN-05",
    "FR-LAB-014": "Component(FE): six tiles from registry data or empty",
    "FR-LAB-015": "AS-PLT-09",
    # platform
    "FR-PLT-001": "AS-HYB-03; Check: DDL annotations (no class A in control.sql)",
    "FR-PLT-002": "AS-HYB-01, AS-HYB-05",
    "FR-PLT-003": (
        "AS-HYB-05, AS-EXIT1-01 (card arrives by ingest); Contract: ingest `published_*` rows "
        "refuse class A and over-length text"
    ),
    "FR-PLT-004": "AS-HYB-05; Test(BE): gateway token expiry",
    "FR-PLT-005": (
        "Check: import-linter + DDL annotation test + data-plane-only class-A lint (AS-PAR-02)"
    ),
    "FR-PLT-006": "Lint: kroker/content-class (AS-PAR-02)",
    "FR-PLT-010": "AS-PLT-08",
    "FR-PLT-011": "AS-PLT-08; Check: DDL grants test",
    "FR-PLT-012": "AS-PLT-07",
    "FR-PLT-015": "AS-PLT-01, AS-PLT-06",
    "FR-PLT-016": "Check: DDL annotation test (every control table has `company_id`)",
    "FR-PLT-017": "AS-PLT-05; QA-5: upgrade with a failed migration leaves the previous version",
    "FR-PLT-018": "AS-PLT-05",
    "FR-PLT-019": "QA-5: log lines and traces carry company, project, run, principal",
    "FR-PLT-020": "AS-PLT-03",
    "FR-PLT-021": "AS-PLT-02",
    "FR-PLT-022": "AS-PLT-07; Test(BE): `prod` refuses the `process` tier",
    "FR-PLT-023": "AS-PLT-07",
    "FR-PLT-024": "QA-4: evaluator sandbox network test",
    "FR-PLT-025": "Inspect: install profiles name no remote sandbox default",
    "FR-PLT-026": "AS-PLT-04",
    "FR-PLT-027": "AS-PLT-03; Inspect: no capability flag on multi-host",
    "FR-PLT-028": "AS-PLT-10",
    "FR-PLT-030": "Check: queue map covers every activity (T043); BE-2: `pools.py` = queue map",
    "FR-PLT-031": "QA-5: a run started on an old queue completes during the drain",
    "FR-PLT-032": "Inspect: no fairness or priority field in any contract (oasdiff/lint review)",
    "FR-PLT-033": "AS-PLT-03",
    "FR-PLT-034": "AS-PLT-09",
    "FR-PLT-040": "AS-CON-04; Check: DDL `secrets` schema grants",
    "FR-PLT-041": "AS-CON-04",
    "FR-HYB-001": "AS-HYB-01, AS-HYB-05",
    "FR-HYB-002": "QA-5: split-plane RLS and namespace check",
    "FR-HYB-003": "AS-HYB-04",
    "FR-HYB-004": "AS-HYB-04, AS-HYB-06",
    "FR-HYB-005": "AS-HYB-05",
    "FR-HYB-006": "QA-5: mTLS required on ingest in hybrid",
}

ids, titles, as_ids = [], {}, set()
for f in FILES:
    s = (D / f).read_text()
    for m in re.finditer(r"^\s*- \*\*(FR-[A-Z]+-\d+)[ *]", s, re.M):
        ids.append((f, m.group(1)))
    as_ids |= set(re.findall(r"\*\*(AS-[A-Z0-9]+-\d+)\*\*", s))
missing = [i for _, i in ids if i not in T]
extra = [k for k in T if k not in {i for _, i in ids}]
bad = set()
for v in T.values():
    for a in re.findall(r"AS-[A-Z0-9]+-\d+", v):
        if a not in as_ids:
            bad.add(a)
cited = set(re.findall(r"AS-[A-Z0-9]+-\d+", " ".join(T.values())))
for v in T.values():
    for m in re.finditer(r"(AS-[A-Z0-9]+)-(\d+)…(\d+)", v):
        cited |= {f"{m.group(1)}-{k:02d}" for k in range(int(m.group(2)), int(m.group(3)) + 1)}
uncited = sorted(as_ids - cited)
if missing or extra or bad or uncited:
    print("uncited", uncited)
    print("missing", missing, "extra", extra, "bad AS", sorted(bad))
    sys.exit(1)

out = [
    "# 027-p7-console — Requirement traceability",
    "",
    "Every functional requirement of the spec, with the acceptance scenarios that",
    "verify it, or the check or inspection that does when no user-facing scenario",
    "can (reviewer finding CHK002). Kinds: **AS-…** acceptance scenario;",
    "**Lint** a Kroker contract lint rule; **Check** a phase-2 contract check;",
    "**Contract** a property of the frozen contract, checked at gate 2;",
    "**Test(BE)** / **Component(FE)** a test the track writes in phase 3;",
    "**QA-n** the QA track stage (p7-delivery §4.3); **Inspect** a review",
    "step. Generated and checked mechanically: every FR appears once and",
    "every scenario id cited exists, and every scenario is cited by at least",
    "one requirement (the trace runs both ways).",
    "Regenerate with `python3 .specify/specs/027-p7-console/gen_traceability.py",
    ".specify/specs/027-p7-console` (the script holds the FR → check map).",
    "",
]
cur = None
for f, i in ids:
    if f != cur:
        out += ["", f"## {f}", "", "| Requirement | Verified by |", "|---|---|"]
        cur = f
    out.append(f"| {i} | {T[i]} |")
n_as = sum(1 for _, i in ids if re.search(r"AS-", T[i]))
out += [
    "",
    f"**Totals:** {len(ids)} requirements; {n_as} verified by at least one",
    f"acceptance scenario; {len(ids) - n_as} by a check, test or inspection only.",
    "",
]
(D / "traceability.md").write_text("\n".join(out))
print("ok", len(ids), n_as)
