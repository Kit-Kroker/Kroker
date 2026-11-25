// Fixture tests for Kroker's eleven lint rules (api/redocly/plugins/kroker.js).
//
// Each rule has a good mini-document that must lint clean and a bad one that
// must report kroker/<rule>. Each test enables only the rule under test. A
// config or plugin the CLI cannot load fails the test with the CLI's stderr.

import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { lintFixture } from './lint.mjs';

const here = fileURLToPath(new URL('.', import.meta.url));
const fixture = (rule, name) => join(here, 'fixtures', rule, name);

function assertLoaded(result) {
  if (result.exitCode === 2) {
    assert.fail(`redocly could not load the config or plugin:\n${result.stderr.trim()}`);
  }
}

function assertClean(result, ruleId) {
  assertLoaded(result);
  const krokerProblems = result.problems.filter((p) => p.ruleId.startsWith('kroker/'));
  assert.deepEqual(
    krokerProblems.map((p) => `${p.ruleId}: ${p.message}`),
    [],
    `expected ${ruleId} fixture to be clean`,
  );
  assert.equal(result.exitCode, 0, `expected exit 0, got ${result.exitCode}`);
}

function assertReports(result, ruleId) {
  assertLoaded(result);
  const hits = result.problems.filter((p) => p.ruleId === ruleId);
  assert.ok(
    hits.length > 0,
    `expected a ${ruleId} problem; got ${JSON.stringify(result.problems.map((p) => p.ruleId))}`,
  );
}

const ON = 'error';

const CASES = [
  { rule: 'permission-required' },
  { rule: 'operation-id-shape' },
  { rule: 'content-class' },
  { rule: 'example-per-response' },
  { rule: 'open-enum' },
  { rule: 'capability-404' },
  { rule: 'starts-work-idempotency' },
  { rule: 'editable-if-match' },
  { rule: 'person-only' },
  { rule: 'mode-union' },
  { rule: 'public-explicit' },
];

describe('kroker lint rules', { concurrency: 4 }, () => {
  for (const { rule } of CASES) {
    const ruleId = `kroker/${rule}`;
    const rules = { [ruleId]: ON };

    test(`${rule}: good fixture is clean`, async () => {
      assertClean(await lintFixture({ fixture: fixture(rule, 'good.yaml'), rules }), ruleId);
    });

    test(`${rule}: bad fixture reports ${ruleId}`, async () => {
      assertReports(await lintFixture({ fixture: fixture(rule, 'bad.yaml'), rules }), ruleId);
    });
  }

  // content-class takes an option: class A is refused unless explicitly allowed.
  test('content-class: class A is clean when allowClassA is true', async () => {
    const rules = { 'kroker/content-class': { severity: ON, allowClassA: true } };
    assertClean(
      await lintFixture({ fixture: fixture('content-class', 'good-class-a-allowed.yaml'), rules }),
      'kroker/content-class',
    );
  });

  test('content-class: class A is reported under default options', async () => {
    const rules = { 'kroker/content-class': ON };
    assertReports(
      await lintFixture({ fixture: fixture('content-class', 'bad-class-a-default.yaml'), rules }),
      'kroker/content-class',
    );
  });
});

// --- qa-chaos (T011): edge cases per rule. Fixtures: fixtures/<rule>/chaos-<name>.yaml.
// `report` cases must produce kroker/<rule>; `clean` cases must produce no kroker/ problem.
// Each test enables only the rule under test; `options` replaces the bare severity.

const CHAOS = [
  { rule: 'permission-required', name: 'empty-string', expect: 'report' },
  { rule: 'permission-required', name: 'null', expect: 'report' },
  { rule: 'permission-required', name: 'number', expect: 'report' },
  { rule: 'permission-required', name: 'boolean', expect: 'report' },
  { rule: 'permission-required', name: 'list', expect: 'report' },
  { rule: 'permission-required', name: 'whitespace-only', expect: 'report' },
  { rule: 'permission-required', name: 'on-path-item-only', expect: 'report' },
  { rule: 'permission-required', name: 'on-parameter-only', expect: 'report' },
  { rule: 'permission-required', name: 'second-operation-unmarked', expect: 'report' },
  { rule: 'operation-id-shape', name: 'no-tag', expect: 'report' },
  { rule: 'operation-id-shape', name: 'two-tags', expect: 'report' },
  { rule: 'operation-id-shape', name: 'all-lowercase-verb-object', expect: 'report' },
  { rule: 'operation-id-shape', name: 'capitalised-domain', expect: 'report' },
  { rule: 'operation-id-shape', name: 'pascal-verb', expect: 'report' },
  { rule: 'operation-id-shape', name: 'double-underscore', expect: 'report' },
  { rule: 'operation-id-shape', name: 'domain-not-the-tag', expect: 'report' },
  { rule: 'operation-id-shape', name: 'digit-in-verb', expect: 'report' },
  { rule: 'operation-id-shape', name: 'trailing-underscore', expect: 'report' },
  { rule: 'operation-id-shape', name: 'no-underscore', expect: 'report' },
  { rule: 'operation-id-shape', name: 'kebab-domain-unconverted', expect: 'report' },
  { rule: 'operation-id-shape', name: 'kebab-tag-wrong-camel', expect: 'report' },
  { rule: 'operation-id-shape', name: 'kebab-tag-camel-domain', expect: 'clean' },
  { rule: 'operation-id-shape', name: 'digits-in-object', expect: 'clean' },
  { rule: 'content-class', name: 'nullable-array-unmarked', expect: 'report' },
  { rule: 'content-class', name: 'nullable-array-marked', expect: 'clean' },
  { rule: 'content-class', name: 'items-unmarked', expect: 'report' },
  { rule: 'content-class', name: 'items-marked', expect: 'clean' },
  { rule: 'content-class', name: 'additional-properties-unmarked', expect: 'report' },
  { rule: 'content-class', name: 'parameter-schema-unmarked', expect: 'report' },
  { rule: 'content-class', name: 'component-schema-referenced-unmarked', expect: 'report' },
  { rule: 'content-class', name: 'component-schema-unreferenced-unmarked', expect: 'report' },
  { rule: 'content-class', name: 'marker-q', expect: 'report' },
  { rule: 'content-class', name: 'marker-lowercase', expect: 'report' },
  { rule: 'content-class', name: 'marker-not-a-string', expect: 'report' },
  { rule: 'content-class', name: 'marker-class-c', expect: 'clean' },
  { rule: 'content-class', name: 'marker-class-d', expect: 'clean' },
  { rule: 'content-class', name: 'class-a-allowed', expect: 'clean', options: {"severity": "error", "allowClassA": true} },
  { rule: 'content-class', name: 'class-a-allowed-unmarked-still-error', expect: 'report', options: {"severity": "error", "allowClassA": true} },
  { rule: 'content-class', name: 'class-a-allowed-bad-value-still-error', expect: 'report', options: {"severity": "error", "allowClassA": true} },
  { rule: 'content-class', name: 'class-a-allow-false', expect: 'report', options: {"severity": "error", "allowClassA": false} },
  { rule: 'content-class', name: 'const-string-needs-no-marker', expect: 'clean' },
  { rule: 'content-class', name: 'format-pattern-need-no-marker', expect: 'clean' },
  { rule: 'content-class', name: 'non-string-needs-no-marker', expect: 'clean' },
  { rule: 'content-class', name: 'one-bad-among-good', expect: 'report' },
  { rule: 'example-per-response', name: 'examples-empty-map', expect: 'report' },
  { rule: 'example-per-response', name: 'only-singular-example', expect: 'report' },
  { rule: 'example-per-response', name: 'no-examples-at-all', expect: 'report' },
  { rule: 'example-per-response', name: 'one-media-type-without', expect: 'report' },
  { rule: 'example-per-response', name: 'second-response-without', expect: 'report' },
  { rule: 'example-per-response', name: 'no-content-204-clean', expect: 'clean' },
  { rule: 'example-per-response', name: 'no-content-mixed-with-ok-clean', expect: 'clean' },
  { rule: 'example-per-response', name: 'examples-by-ref-clean', expect: 'clean' },
  { rule: 'example-per-response', name: 'two-media-types-both-with-examples-clean', expect: 'clean' },
  { rule: 'open-enum', name: 'marker-string-true', expect: 'report' },
  { rule: 'open-enum', name: 'marker-number', expect: 'report' },
  { rule: 'open-enum', name: 'marker-null', expect: 'report' },
  { rule: 'open-enum', name: 'no-marker-top-level', expect: 'report' },
  { rule: 'open-enum', name: 'enum-nested-in-items', expect: 'report' },
  { rule: 'open-enum', name: 'enum-nested-in-property', expect: 'report' },
  { rule: 'open-enum', name: 'enum-in-component-schema', expect: 'report' },
  { rule: 'open-enum', name: 'enum-in-parameter-schema', expect: 'report' },
  { rule: 'open-enum', name: 'marker-false-clean', expect: 'clean' },
  { rule: 'open-enum', name: 'marker-true-clean', expect: 'clean' },
  { rule: 'open-enum', name: 'nested-marked-clean', expect: 'clean' },
  { rule: 'open-enum', name: 'const-without-enum-clean', expect: 'clean' },
  { rule: 'open-enum', name: 'single-value-enum-unmarked', expect: 'report' },
  { rule: 'open-enum', name: 'second-enum-unmarked', expect: 'report' },
  { rule: 'capability-404', name: 'no-capability-no-404-clean', expect: 'clean' },
  { rule: 'capability-404', name: 'capability-no-404', expect: 'report' },
  { rule: 'capability-404', name: 'capability-with-4xx-range-only', expect: 'report' },
  { rule: 'capability-404', name: 'capability-default-only', expect: 'report' },
  { rule: 'capability-404', name: 'capability-other-4xx-only', expect: 'report' },
  { rule: 'capability-404', name: 'capability-with-404-clean', expect: 'clean' },
  { rule: 'capability-404', name: 'capability-404-by-ref-clean', expect: 'clean' },
  { rule: 'capability-404', name: '404-without-capability-clean', expect: 'clean' },
  { rule: 'starts-work-idempotency', name: 'header-no-status', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'status-no-header', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'neither', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'header-name-trailing-space', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'header-in-query', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'header-in-cookie', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'header-misspelled', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'header-by-ref-wrong-location', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'status-wrong-code', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'status-default-only', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'marker-false-neither-clean', expect: 'clean' },
  { rule: 'starts-work-idempotency', name: 'marker-absent-neither-clean', expect: 'clean' },
  { rule: 'starts-work-idempotency', name: 'marker-string-true', expect: 'report' },
  { rule: 'starts-work-idempotency', name: 'header-by-ref-clean', expect: 'clean' },
  { rule: 'starts-work-idempotency', name: 'header-at-path-item-clean', expect: 'clean' },
  { rule: 'editable-if-match', name: 'header-no-status', expect: 'report' },
  { rule: 'editable-if-match', name: 'status-no-header', expect: 'report' },
  { rule: 'editable-if-match', name: 'neither', expect: 'report' },
  { rule: 'editable-if-match', name: 'header-name-trailing-space', expect: 'report' },
  { rule: 'editable-if-match', name: 'header-in-query', expect: 'report' },
  { rule: 'editable-if-match', name: 'header-in-cookie', expect: 'report' },
  { rule: 'editable-if-match', name: 'header-misspelled', expect: 'report' },
  { rule: 'editable-if-match', name: 'header-by-ref-wrong-location', expect: 'report' },
  { rule: 'editable-if-match', name: 'status-wrong-code', expect: 'report' },
  { rule: 'editable-if-match', name: 'status-default-only', expect: 'report' },
  { rule: 'editable-if-match', name: 'marker-false-neither-clean', expect: 'clean' },
  { rule: 'editable-if-match', name: 'marker-absent-neither-clean', expect: 'clean' },
  { rule: 'editable-if-match', name: 'marker-string-true', expect: 'report' },
  { rule: 'editable-if-match', name: 'header-by-ref-clean', expect: 'clean' },
  { rule: 'editable-if-match', name: 'header-at-path-item-clean', expect: 'clean' },
  { rule: 'person-only', name: 'no-403', expect: 'report' },
  { rule: 'person-only', name: '403-only-other-code', expect: 'report' },
  { rule: 'person-only', name: '403-without-code', expect: 'report' },
  { rule: 'person-only', name: '403-without-content', expect: 'report' },
  { rule: 'person-only', name: '403-code-near-miss', expect: 'report' },
  { rule: 'person-only', name: 'other-4xx-only', expect: 'report' },
  { rule: 'person-only', name: '403-code-const-clean', expect: 'clean' },
  { rule: 'person-only', name: '403-code-open-enum-clean', expect: 'clean' },
  { rule: 'person-only', name: '403-by-ref-component-clean', expect: 'clean' },
  { rule: 'person-only', name: '403-by-ref-component-wrong-code', expect: 'report' },
  { rule: 'person-only', name: 'oneOf-of-two-refs-clean', expect: 'clean' },
  { rule: 'person-only', name: 'anyOf-of-two-refs-clean', expect: 'clean' },
  { rule: 'person-only', name: 'allOf-of-two-refs-clean', expect: 'clean' },
  { rule: 'person-only', name: 'oneOf-without-the-code', expect: 'report' },
  { rule: 'person-only', name: 'principal-kroker-no-403-clean', expect: 'clean' },
  { rule: 'person-only', name: 'principal-absent-no-403-clean', expect: 'clean' },
  { rule: 'person-only', name: 'principal-person-capitalised-no-403-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'marked-but-no-oneof', expect: 'report' },
  { rule: 'mode-union', name: 'marker-string-true', expect: 'report' },
  { rule: 'mode-union', name: 'marked-single-branch', expect: 'report' },
  { rule: 'mode-union', name: 'branch-mode-not-fixed', expect: 'report' },
  { rule: 'mode-union', name: 'branch-without-mode-property', expect: 'report' },
  { rule: 'mode-union', name: 'two-branches-same-mode', expect: 'report' },
  { rule: 'mode-union', name: 'branch-mode-two-values', expect: 'report' },
  { rule: 'mode-union', name: 'flat-run-payload', expect: 'report' },
  { rule: 'mode-union', name: 'flat-run-payload-three-values', expect: 'report' },
  { rule: 'mode-union', name: 'flat-run-payload-swarm-and-other', expect: 'report' },
  { rule: 'mode-union', name: 'flat-payload-marked-false', expect: 'report' },
  { rule: 'mode-union', name: 'fixed-chain-unmarked-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'fixed-chain-one-element-enum-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'unrelated-mode-shadow-live-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'no-mode-at-all-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'anyof-two-fixed-branches-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'enum-branches-clean', expect: 'clean' },
  { rule: 'mode-union', name: 'three-distinct-branches-clean', expect: 'clean' },
  { rule: 'public-explicit', name: 'empty-security-public-false', expect: 'report' },
  { rule: 'public-explicit', name: 'empty-security-public-string-true', expect: 'report' },
  { rule: 'public-explicit', name: 'empty-security-public-null', expect: 'report' },
  { rule: 'public-explicit', name: 'empty-security-public-number', expect: 'report' },
  { rule: 'public-explicit', name: 'empty-security-no-marker', expect: 'report' },
  { rule: 'public-explicit', name: 'marker-with-secured-operation', expect: 'report' },
  { rule: 'public-explicit', name: 'marker-inherits-root-security', expect: 'report' },
  { rule: 'public-explicit', name: 'marker-no-security-anywhere', expect: 'report' },
  { rule: 'public-explicit', name: 'secured-operation-marker-false', expect: 'report' },
  { rule: 'public-explicit', name: 'secured-operation-no-marker-clean', expect: 'clean' },
  { rule: 'public-explicit', name: 'inherits-root-no-marker-clean', expect: 'clean' },
  { rule: 'public-explicit', name: 'public-overrides-root-clean', expect: 'clean' },
  { rule: 'public-explicit', name: 'second-operation-bare-empty-security', expect: 'report' },
];

describe('kroker lint rules: chaos cases', { concurrency: 4 }, () => {
  for (const { rule, name, expect, options } of CHAOS) {
    const ruleId = `kroker/${rule}`;
    const rules = { [ruleId]: options ?? ON };
    const file = fixture(rule, `chaos-${name}.yaml`);

    if (expect === 'clean') {
      test(`${rule}: chaos ${name} is clean`, async () => {
        assertClean(await lintFixture({ fixture: file, rules }), ruleId);
      });
    } else {
      test(`${rule}: chaos ${name} reports ${ruleId}`, async () => {
        assertReports(await lintFixture({ fixture: file, rules }), ruleId);
      });
    }
  }
});
