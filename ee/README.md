# `ee/` — Enterprise

Source-available Enterprise code. Everything in the repository outside this
directory is MIT-licensed; `ee/` is under the Kroker Enterprise license
(product spec v14 §16.1, "Model").

- **One repository, one CI, one image.** Enterprise code sits beside the core
  and is built and tested with it.
- **Readable by anyone, usable in production with a key.** A self-hosted
  instance without a key runs as Community. The `kroker-foss` mirror is
  published with `ee/` removed.
- **The licence text is not final.** v14 §16.1 has a lawyer check the MIT and
  Enterprise texts before the first public release. Until then this notice is
  a statement of intent, not a licence grant.

## The rule: core never imports `ee/`

Constitution VI ("Safety and Quality Are Never Paid"):

- Core code MUST NOT import `ee/`. Imports go one way: `ee/` imports core.
- `ee/` registers implementations of the core's extension points. The core
  defines those extension points and ships without any Enterprise
  implementation of them.
- The core suite MUST pass with `ee/` deleted. Containment, gates, ADR-6,
  per-task sandboxes, trust zones, secret handling, benchmarks and
  measurement are in the core: a Community user never runs a less safe
  factory.
- The UI renders by capabilities, never by checking the edition name.

## How the rule is enforced

`scripts/check_core_without_ee.py` copies the tracked tree (`git ls-files`) to
a temporary directory, deletes `ee/`, makes the copy a checkout of one commit
with the checkout's `node_modules/` linked in, and runs the fast pytest tier.
It runs as the CI job `core-without-ee` and as the `scripts/verify.py` gate of
the same name, so a core import of `ee/` fails the build even where `ee/` is
present.

## Status

Phase 2 of the production-console programme (spec 027) creates this directory
with this file only, so the job above has a real directory to delete. No
Enterprise-only operation is in the frozen `api/` contracts; the first one
arrives by change request. The extension-point registry is M0 work (BE-4).
