# Open questions: decision sheet for gate 1

*Written 2026-11-24 for P7 phase 1 (`docs/roadmap/p7-delivery.md` §2).* Every
question in `decision.md` §22 that is still open, with the options, what each
changes in the contracts, a recommendation and how it closes. Gate 1 needs an
answer in each **Owner's answer** line, or a measurement result for
the three that close by measurement.

> **Numbering (renamed 2026-11-24, owner).** The assessment's ids collided
> with the PRD's open questions (PRD OQ-3 is per-run memory banks, PRD OQ-10
> is grace retention). They are now **P7-OQ-n**. OQ-11 keeps its PRD number:
> it is the PRD's question.

## Summary

| # | Question | Closes by | Recommendation | Contract impact |
|---|---|---|---|---|
| P7-OQ-3 | Bundled IdP for installs without one | owner | Keycloak in an optional compose profile | low: install only |
| P7-OQ-4 | Role list | owner | 7 fixed roles in Community; others are Enterprise custom roles | **high**: role enum, permission matrix, "Who decides" |
| P7-OQ-7 | Does `sdlc run` without a server survive | owner | No: the CLI always goes through the API; `dev` profile signs in a dev principal | **high**: CLI surface in the contract |
| P7-OQ-10 | Pipeline roles vs swarm roles | owner | Both: swarm roles are gateway permission roles; a roster entry is (gateway role, agent definition) | **high**: roster schema, `roles.yaml` |
| P7-OQ-9 | Lab hidden tier: which benchmark, who writes generators | owner | `deveval-*` cases; generators by the QA track | medium: case-set schemas |
| OQ-11 | Memory bank per project or per repository | owner (+ Q3) | Per repository, project recall = union; the API is project-scoped either way | low if the API is project-scoped |
| P7-OQ-H1 | Class-B data in hybrid | owner | Customer-key encryption with the codec-server pattern; mark class-B fields in the contract now | **high**: every class-B field |
| P7-OQ-5 | Community sandbox default | measurement | Measure runc / runsc / Kata at $0 on recorded branches | none (runtime choice) |
| P7-OQ-12 | Temporal priority and fairness keys | measurement | Pin the Temporal server first; spike; quotas-only if not GA | none (queue config) |
| P7-OQ-6 | Relicensing to MIT: when | owner | Before the first external install; not a gate-1 blocker | none |

**Status 2026-11-24 (owner):** every recommendation accepted, P7-OQ-4
included (after the library comparison below); P7-OQ-5 and P7-OQ-12 were
measured: P7-OQ-5 meets its rule (gVisor is the default); P7-OQ-12 was
adopted by the owner on the proposed reading.

The four with **high** contract impact (P7-OQ-4, P7-OQ-7, P7-OQ-10, P7-OQ-H1) are the ones
that must be right before gate 2; the rest can be corrected later at low cost.

---

## P7-OQ-3 — Bundled identity provider

**Question.** ADR-30 makes OIDC the only sign-in. v14 §16.3 promises
Community "local accounts; invite by email". Installs without a corporate IdP
need something to hold those accounts.

| Option | For | Against |
|---|---|---|
| **Keycloak** | Apache-2.0, OIDC-certified, mature; local users, invites, email flows, social login, federation to LDAP/AD | Heavy: a JVM, roughly 0.5–1 GB RAM; its admin UI is a second console to explain |
| Zitadel | Lighter (Go), modern multi-tenant model | Licence changed in its v3 line (check AGPL implications for bundling in the legal review) |
| Authentik | Python, friendly UI | Another stack to operate; smaller OIDC-certification record |
| Dex | Tiny, Apache-2.0 | A federation broker: no real local user management or invite flow |
| None | Nothing to ship | Breaks v14's "local accounts" for Community; small teams cannot install |

**Recommendation.** Keycloak in an optional compose profile (`idp`), with a
realm and the Kroker client provisioned at install; customers with their own
IdP leave the profile off. Licence facts are checked in the same legal review
as P7-OQ-6.

**Contract impact.** None on `api/`; install and bootstrap only.

**Owner's answer (2026-11-24):** recommendation accepted.

## P7-OQ-4 — Role list

**Question.** v14 §13.1 lists ten roles (Owner, Tech lead, Product owner,
Developer, Designer, QA, Marketing, Lead, Platform engineer, Viewer); v14
§16.3 gives Community seven fixed roles (Owner, Tech lead, Product owner,
Developer, Designer, QA, Viewer) and puts custom roles in Enterprise.

| Option | For | Against |
|---|---|---|
| **7 fixed in Community; custom roles in `ee/`** | Matches §16.3; the generated matrix test stays small; Marketing, Lead and Platform engineer become examples of custom roles | A team that wants "Platform engineer" in Community maps it to Developer or Tech lead |
| 10 fixed everywhere | Matches §13.1's screens | Three roles with no decision of their own in "Who decides"; contradicts §16.3 |
| Fully custom from the start | Most flexible | Custom roles are an Enterprise feature by v14; the permission matrix becomes data, not code |

**Recommendation.** Seven fixed roles in the core, as an **open enum** in the
contract (constitution: enums that grow are open), so Enterprise custom roles
need no breaking change. Default "Who decides": clarify → Product owner;
architecture, plan, task gates, tool escalations, risky actions → Tech lead;
design review → Designer; merge → Tech lead; deploy → Tech lead; budget →
Owner; `swarm.checks_undecided` → Tech lead.

**Contract impact.** High: the role enum, the permission table behind
`x-kroker-permission`, the "Who decides" schema and its defaults.

### Library for roles and permissions (owner asked, 2026-11-24)

What Kroker needs from it (concept §10.3, ADR-30): roles **per project**
(Owner also company-wide); a permission table in code that a generated test
walks against every contract operation's `x-kroker-permission`; **async**
checks (django-modern-rest controllers are async); every query scoped to
the principal's projects; custom roles and IdP groups as an Enterprise
implementation of the `AccessControl` extension point; agent sessions bound
to the intersection of role tools and their on-behalf-of (enforced in the
agent gateway, not here). django-modern-rest is not DRF, so DRF permission
classes and the libraries built on them do not plug in.

| Option | Model | Per-project roles | Async | Maintenance (searched 2026-11-24) | Fit |
|---|---|---|---|---|---|
| Django built-in Groups and Permissions | global groups, model permissions | no: a group is global | yes since Django 5.2 (`ahas_perm`, async backends) | Django | base layer only |
| **django-guardian** | object permissions in a generic table | by granting each permission on each project object | no async API found | active, 3.x | poor: row per user × permission × project, generic joins, no roles |
| **django-rules** | predicates in code, no DB | yes, as predicates over a membership | no (sync predicates) | last release 3.5, little activity | idea fits, library does not (sync, quiet) |
| **django-role-permissions** | roles as code, stored as Django groups | no: roles are global per user | no | active, 3.x | poor: no project scope |
| **django-organizations** | organisations, members, invitations | membership yes, permission matrix no | no | active | partial: account model only |
| **django-scopes** (pretix) | managers refuse unscoped queries | n/a: scoping, not roles | sync context manager | stable, low activity | the scoping idea, for any option |
| **PyCasbin** | policy engine; "RBAC with domains" model (role per user per domain) | yes, natively (domain = project) | has an async enforcer | active; Open edX chose it in 2025 | good, at the cost of a policy DSL and a policy store |
| OpenFGA / SpiceDB | Zanzibar relationship service | yes | yes (service) | active (CNCF / AuthZed) | too much for a self-hosted single company: one more service to run |

**Recommendation.** No Django library covers the requirement as a whole: the
role libraries are global or sync, the object-permission libraries store a
row per permission, and the policy engines add a DSL or a service. Write a
small core module (estimated at a few hundred lines) on Django's own async
auth API:

- a `Membership(user, project, role)` model, Owner also on the company;
- `ROLE_PERMISSIONS`: one reviewed table in code, permission strings as in
  the contract;
- a custom auth backend implementing `ahas_perm(user, perm, obj=project)`
  (Django 5.2 async backends), so controllers call the standard
  `await user.ahas_perm("work.start", project)`;
- a project-scoped manager that refuses a query without the principal's
  project set (the django-scopes idea, written async);
- the generated matrix test reads `ROLE_PERMISSIONS` and the contract
  directly.

The same check sits behind the `AccessControl` extension point, so `ee/` can
replace the table with custom roles and IdP groups (PyCasbin's RBAC with
domains is the first candidate there) without touching controllers.

**Owner's answer (2026-11-24):** both recommendations accepted: seven fixed
Community roles (open enum) with the default "Who decides" above, and a
small core module on Django's async auth API behind `AccessControl`, no
third-party roles library.

## P7-OQ-7 — Does `sdlc run` without a server survive?

**Question.** Today the CLI talks to Temporal directly. ADR-30 makes every
surface act through the public API as a principal.

| Option | For | Against |
|---|---|---|
| **The CLI always goes through the API** | One code path, one authorization, one audit (constitution V); nothing to keep in sync | Local single-user use needs the compose `dev` stack running |
| Keep a serverless local mode | Fast start for one developer | A second write path with no principal and no audit; every feature is built twice or diverges |

**Recommendation.** Through the API, always. The compose `dev` profile
(concept §17) runs a dev principal signed in automatically, so local use is
`docker compose --profile dev up` plus the same CLI. Internal tooling that is
not a product surface (benchmarks, replay, doctor) may keep talking to
Temporal as a system principal, and the plan names each such tool.

**Contract impact.** High: every CLI command becomes a contract operation
(start, list, answer, steer, cancel, benchmark start/score).

**Owner's answer (2026-11-24):** recommendation accepted.

## P7-OQ-10 — Pipeline roles and swarm roles

**Question.** Kroker's pipeline has roles (clarify, architect, planner, dev,
reviewer, qa, merge_verdict…) defined in `agents/`. v14 gives swarms five
roles (researcher, builder, reviewer, auditor, coordinator), each with a
gateway tool set.

| Option | For | Against |
|---|---|---|
| Map pipeline roles onto the five | One vocabulary | Lossy: dev and devops_planner both "builder", qa and reviewer both "reviewer", and their prompts differ |
| Rosters define their own roles | Free | Every roster invents tool grants; the gateway's role table stops being a fixed, tested table |
| **Both, on different axes** | The five are **permission roles** (what the gateway lets a session do); a roster entry is a pair (permission role, agent definition from the registry), e.g. (builder, `dev`), (reviewer, `reviewer`), (reviewer, `qa`) | Two words called "role"; the UI must name them apart ("Can do" vs "Agent") |

**Recommendation.** Both, on different axes. The gateway's role table stays
five fixed rows with a CI test that none reaches the system zone; ADR-6's
family check runs on the agent definition's model.

**Contract impact.** High: the roster schema, `api/agent-gateway/roles.yaml`,
the session token's claims.

**Owner's answer (2026-11-24):** recommendation accepted.

## P7-OQ-9 — Lab hidden tier

**Question.** Which benchmark gets the hidden tier first, and who writes its
variant generators? A benchmark without generators stays out of the hidden
tier (ADR-35).

| Option | For | Against |
|---|---|---|
| **`deveval-*` (geotext, hone, lice, particle-swarm-optimization, readtime, stocktrends)** | Already graded by held-out oracle suites (BENCHMARK.md Tier A); generators are parameterised variants of those oracles | Python libraries only; one language |
| Greenfield cases (`todo-api-greenfield`, `add-login-greenfield`) | Product-shaped | No held-out oracles today |
| All cases | Broad | Generators per case are hand work; the Lab waits on all of them |

**Recommendation.** `deveval-*` first. Generators are test work, so the QA
track writes them in phase 3 (they never touch backend code, which keeps
them independent of what they grade).

**Contract impact.** Medium: case-set, variant and seed schemas in the
data-plane contract and system-zone tables.

**Owner's answer (2026-11-24):** recommendation accepted.

## OQ-11 — Memory bank per project or per repository

**Question.** A console project may span several repositories; a Hindsight
bank today is per repository (`project:<repo>`). PRD OQ-11, same question.

| Option | For | Against |
|---|---|---|
| **Per repository; project recall = union of its repositories' banks** | No migration; code knowledge stays with the code it describes; a repository shared by two projects is not split | A multi-repo project recalls across several banks (fan-out) |
| Per project | One bank per team context | Migration; a repository in two projects is duplicated or split |
| Both | Project-level knowledge (decisions, people) apart from code knowledge | Two scopes to explain; Brain (ADR-33) already holds project-level documents |

**Recommendation.** Per repository, with project recall as the union. With
Brain holding project-level documents (ADR-33), a project bank adds little.
Q3 (no measured memory benefit in R027) argues for the cheapest option
rather than a migration. The contract exposes recall **by project** either
way, so this choice stays behind the API.

**Plan change this implies.** If accepted, Q3's measurement no longer needs
to finish before gate 1; it stays a backend-track item (BE-3) that must
close before the Recall screen is integrated.

**Owner's answer (2026-11-24):** recommendation accepted.

## P7-OQ-H1 — Class-B data in hybrid

**Question.** Work-item titles, chat messages, decision titles and leads are
class B (concept §6.3). In hybrid our control plane would hold them. And
`KrokerTitle` is a Temporal search attribute: search attributes are not
encrypted by payload codecs.

| Option | For | Against |
|---|---|---|
| **Encrypt with a customer-held key (codec-server pattern)** | Same pattern M10 already adopts for Temporal payloads: the control plane stores ciphertext; the browser decodes through a codec endpoint on the data-plane gateway in the customer network | No server-side search or sort on class-B text in hybrid; `KrokerTitle` leaves visibility in hybrid (title goes to the encrypted memo) |
| Move class B to the data plane | Strongest: nothing readable leaves the customer | The control plane lists ids only; every list joins two planes in the browser; chat lives in the data plane |
| Keep plaintext in our control plane | Simplest | Customer text in our cloud; likely a blocker for the customers who want hybrid |

**Recommendation.** Customer-key encryption with the codec-server pattern.
To keep hybrid a deployment change, mark every class-B field in the contract
now (`x-kroker-content-class: B`) and route the SPA's rendering of those
fields through one decode hook that is a no-op in self-hosted.

**Contract impact.** High: an extension on every class-B field, title search
documented as self-hosted only, and the `KrokerTitle` attribute marked
self-hosted only in ADR-31.

**Owner's answer (2026-11-24):** recommendation accepted.

## P7-OQ-5 — Community sandbox default (measurement)

**Question.** Is gVisor (`runsc`) the Community default for the `container`
tier, and what are the per-tier fallbacks (ADR-29)?

**Measurement, $0.** No model calls: replay the build, install and test
commands of the surviving integration branches (`../scratch-repos/<case>`)
for the benchmark cases under `runc`, `runsc` and Kata. Record wall-clock
per step, failures and compatibility gaps, and whether test results match
`runc`. This host has `/dev/kvm` and Docker; `runsc` and Kata need
installing for the spike.

**Decision rule (proposed).** `runsc` becomes the default if its median
slowdown on install + build + test is under 1.5× `runc` and no case changes
its test result; otherwise rootless + seccomp is the default and `runsc` a
hardened profile. Kata is `microvm` wherever KVM exists.

**Owner's answer (2026-11-24):** measurement and decision rule accepted.
**Result (2026-11-24): `runsc` is the Community default.** Interleaved
runs on the five round-026 branches: install + test median 1.15× `runc`
(worst 1.19×), identical test results; Kata on QEMU 1.28× (wall 1.54×,
VM start included). Evidence: `measurements/p7-oq5-sandbox-runtimes.md`.

## P7-OQ-12 — Temporal priority and fairness keys (measurement)

**Question.** Are task-queue priority and per-project fairness keys usable on
the Temporal server Kroker pins (ADR-9 amendment, ADR-34)?

**Prerequisite.** `docker-compose.yml` runs `temporalio/temporal:latest`.
Pin an exact server version first; the measurement is only valid for it.

**Measurement, $0.** Two synthetic projects flood one queue with no-op
activities, one at ten times the other's rate. Check that the smaller
project's tasks are dispatched at their fair share with fairness keys set,
and in priority order with priorities set.

**Decision rule.** Use them if they work and are generally available on the
pinned version; otherwise P7 relies on gateway quotas and swarm bounds only,
and the contract carries no priority field.

**Owner's answer (2026-11-24):** pin first, then the spike; decision rule accepted.
**Result (2026-11-24):** both work on Server 1.32.2. Priority keys work
with no configuration; fairness keys work once `matching.useNewMatcher`,
`matching.enableFairness` and `matching.enableMigration` are on. Both order
tasks per partition, so with the default 4 partitions they are approximate.
Proposed: adopt, with the fairness key = project id, set by Kroker and not
exposed in the contract, and quotas still the first line. Needs the
owner's sign-off because fairness is opt-in and its GA status is unclear.
Evidence: `measurements/p7-oq12-priority-fairness.md`.
**Owner's sign-off (2026-11-24):** adopted as proposed.

## P7-OQ-6 — Relicensing the core to MIT

**Question.** v14 §16.1 puts the core under MIT; the repository is
Apache-2.0 with a NOTICE file (`pyproject.toml`, `LICENSE`, `NOTICE`).

**Facts.** Nearly every commit is by the owner (plus dependabot and the
benchmark worker identity), so contributor consent is not a blocker; the
change is the licence files, headers, `pyproject.toml`, and the legal review
v14 asks for (which can also check the bundled IdP's licence, P7-OQ-3).

**Recommendation.** Do it before the first external install, as decided.
It changes no contract, so it does not block gate 1.

**Owner's answer (2026-11-24):** recommendation accepted: before the first external install.
