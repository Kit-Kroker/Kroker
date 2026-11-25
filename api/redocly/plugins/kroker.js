'use strict';

// Kroker's Redocly lint plugin: the eleven rules that hold `api/` together.
//
// Shape: a CommonJS module whose default export is a plugin creator. Each rule
// is a factory taking the rule's config, so an option written as
// `kroker/content-class: { severity: error, allowClassA: true }` reaches the
// rule as `options.allowClassA`. Rule visitors are Redocly typed visitors: a
// top-level method such as `Schema(schema, ctx)` runs once for every schema in
// the document, at the place it is defined, however often it is referenced.
//
// The behaviour of each rule is pinned by good and bad fixture documents in
// api/redocly/tests/fixtures/<rule>/ (run: npm -w api test). Change a rule and
// its fixtures together. The markers are defined in api/CONVENTIONS.md.

const CAPABILITY = 'x-kroker-capability';
const CONTENT_CLASS = 'x-kroker-content-class';
const MODE_FIELDS = 'x-kroker-mode-fields';
const PERMISSION = 'x-kroker-permission';
const PRINCIPAL = 'x-kroker-principal';
const PUBLIC = 'x-kroker-public';
const OPEN_ENUM = 'x-open-enum';

const RUN_MODES = ['chain', 'swarm'];
const COMPOSITION_KEYWORDS = ['oneOf', 'anyOf', 'allOf'];
const MAX_REF_CHAIN = 10;

/* ------------------------------------------------------------------ helpers */

const ANY_VALUE = Symbol('any value');

function isObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function has(object, key) {
  return isObject(object) && Object.prototype.hasOwnProperty.call(object, key);
}

function isRef(node) {
  return isObject(node) && typeof node.$ref === 'string';
}

function isBlank(value) {
  return value === undefined || value === null || (typeof value === 'string' && value.trim() === '');
}

function show(value) {
  return JSON.stringify(value) ?? String(value);
}

function list(values) {
  return values.length <= 1 ? values.join('') : `${values.slice(0, -1).join(', ')} or ${values[values.length - 1]}`;
}

// Where to report on a node: the first of `keys` it has, else the node itself.
function reportOn(node, location, ...keys) {
  for (const key of keys) {
    if (has(node, key)) return location.child([key]).key();
  }
  return location;
}

// Follows a chain of $ref starting from the file `from` (the source's
// absoluteRef). Returns the target and the file it lives in, so that a ref
// inside the target is resolved against the target's own file; null when a
// link cannot be resolved.
function deref(node, from, resolve) {
  let current = node;
  for (let hops = 0; isRef(current) && hops < MAX_REF_CHAIN; hops++) {
    const target = resolve(current, from);
    if (target.node === undefined || !target.location) return null;
    current = target.node;
    from = target.location.source.absoluteRef;
  }
  return isRef(current) ? null : { node: current, from };
}

// The oneOf / anyOf / allOf branches of a schema.
function branchesOf(schema) {
  return COMPOSITION_KEYWORDS.flatMap((keyword) =>
    Array.isArray(schema[keyword]) ? schema[keyword].filter(isObject) : [],
  );
}

function documentsStatus(operation, status) {
  return !isBlank(isObject(operation.responses) ? operation.responses[status] : undefined);
}

/* ------------------------------------------- operations that take a header */

// The parameters an operation receives: its path item's, then its own.
function* effectiveParameters(operation, pathItem) {
  if (isObject(pathItem) && Array.isArray(pathItem.parameters)) {
    yield* pathItem.parameters;
  }
  if (Array.isArray(operation.parameters)) yield* operation.parameters;
}

function takesHeader(operation, pathItem, header, from, resolve) {
  for (const parameter of effectiveParameters(operation, pathItem)) {
    const target = deref(parameter, from, resolve);
    if (target !== null && target.node.name === header && target.node.in === 'header') return true;
  }
  return false;
}

// `x-kroker-<marker>: true` makes an operation take a header and document a
// status. The two halves are checked and reported separately.
function guardedBy({ marker, header, status }) {
  return () => ({
    Operation(operation, { report, location, resolve, parent }) {
      // A typo'd marker must not silently disable the rule.
      if (has(operation, marker) && typeof operation[marker] !== 'boolean') {
        report({
          message: `${marker} must be a boolean (true or false); got ${show(operation[marker])}.`,
          location: reportOn(operation, location, marker),
        });
        return;
      }
      if (operation[marker] !== true) return;
      const at = reportOn(operation, location, marker);
      if (!takesHeader(operation, parent, header, location.source.absoluteRef, resolve)) {
        report({
          message: `Operation with ${marker}: true must take an ${header} header parameter.`,
          location: at,
        });
      }
      if (!documentsStatus(operation, status)) {
        report({
          message: `Operation with ${marker}: true must document a ${status} response.`,
          location: at,
        });
      }
    },
  });
}

/* ------------------------------------------------- schema walks through refs */

// Answers whether a schema admits a property with a given value. The memos
// make the walk finite on cyclic references.
function createSeeker(resolve) {
  const valueMemo = new Map();
  const propertyMemo = new Map();

  // Whether a value of `schema` can be `value`.
  function admitsValue(schema, value, from) {
    const target = deref(schema, from, resolve);
    if (target === null || !isObject(target.node)) return false;
    const { node, from: file } = target;
    if (valueMemo.has(node)) return valueMemo.get(node);
    valueMemo.set(node, false);
    const pinned = node.const === value || (Array.isArray(node.enum) && node.enum.includes(value));
    const admits = pinned || branchesOf(node).some((branch) => admitsValue(branch, value, file));
    valueMemo.set(node, admits);
    return admits;
  }

  // Whether an object valid against `schema` can carry `name: value`. A
  // property that pins nothing (no const, no enum) documents no specific value
  // and does not count.
  function admitsProperty(schema, name, value, from) {
    const target = deref(schema, from, resolve);
    if (target === null || !isObject(target.node)) return false;
    const { node, from: file } = target;
    if (propertyMemo.has(node)) return propertyMemo.get(node);
    propertyMemo.set(node, false);
    const property = isObject(node.properties) ? node.properties[name] : undefined;
    const declared = isObject(property) && admitsValue(property, value, file);
    const admits = declared || branchesOf(node).some((branch) => admitsProperty(branch, name, value, file));
    propertyMemo.set(node, admits);
    return admits;
  }

  return { admitsProperty };
}

// The values `mode` can take in an object valid against a schema: ANY_VALUE,
// or the set of literals it is fixed to.
function createModeReader(resolve) {
  const memo = new Map();

  function literalsOf(properties, from) {
    const mode = isObject(properties) ? properties.mode : undefined;
    if (!isObject(mode)) return ANY_VALUE;
    const target = deref(mode, from, resolve);
    if (target === null) return new Set();
    if (!isBlank(target.node.const)) return new Set([target.node.const]);
    return Array.isArray(target.node.enum) ? new Set(target.node.enum) : ANY_VALUE;
  }

  function intersect(left, right) {
    if (left === ANY_VALUE) return right;
    if (right === ANY_VALUE) return left;
    return new Set([...left].filter((value) => right.has(value)));
  }

  function modeSet(schema, from) {
    const target = deref(schema, from, resolve);
    if (target === null || !isObject(target.node)) return ANY_VALUE;
    const { node, from: file } = target;
    if (memo.has(node)) return memo.get(node);
    memo.set(node, ANY_VALUE);
    let values = literalsOf(node.properties, file);
    for (const member of Array.isArray(node.allOf) ? node.allOf.filter(isObject) : []) {
      values = intersect(values, modeSet(member, file));
    }
    memo.set(node, values);
    return values;
  }

  return { modeSet };
}

// The one literal a set fixes a value to, else undefined.
function singleValue(values) {
  return values !== ANY_VALUE && values.size === 1 ? [...values][0] : undefined;
}

/* ------------------------------------------------------------------- rules */

const rules = {
  /* Every operation names the permission it needs (api/permissions.yaml). */
  'permission-required': () => ({
    Operation(operation, { report, location }) {
      const permission = operation[PERMISSION];
      if (typeof permission !== 'string' || permission.trim() === '') {
        report({
          message: `${PERMISSION} must be a non-empty permission string, once per operation.`,
          location: reportOn(operation, location, PERMISSION, 'operationId'),
        });
      }
    },
  }),

  /* operationId is <domain>_<verb><Object>, and the one tag names the domain
   * (a multi-word domain is tagged in kebab case: agentAccess, agent-access). */
  'operation-id-shape': () => ({
    Operation(operation, { report, location }) {
      const { operationId } = operation;
      // <domain> is lower camel case (agentAccess), <verb> lower camel, <Object> Pascal.
      if (typeof operationId !== 'string' || !/^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$/.test(operationId)) {
        report({
          message: `operationId must be <domain>_<verb><Object>, e.g. identity_getMe; got ${show(operationId)}.`,
          location: reportOn(operation, location, 'operationId'),
        });
        return;
      }
      const domain = operationId.slice(0, operationId.indexOf('_'));
      const kebab = domain.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
      const tags = Array.isArray(operation.tags) ? operation.tags : [];
      if (tags.length !== 1 || (tags[0] !== domain && tags[0] !== kebab)) {
        report({
          message: `Operation ${operationId} must carry exactly one tag naming its domain, ${
            kebab === domain ? show(domain) : list([domain, kebab])
          }; got ${show(operation.tags)}.`,
          location: reportOn(operation, location, 'tags', 'operationId'),
        });
      }
    },
  }),

  /* A free-text string declares its content class. Class A is customer
   * content, allowed only where the rule is configured with `allowClassA:
   * true` (the data-plane document). A string that is already constrained
   * (enum, const, format, pattern) is not free text. */
  'content-class': (options) => {
    const classAAllowed = isObject(options) && options.allowClassA === true;
    const allowed = classAAllowed ? ['A', 'B', 'C', 'D'] : ['B', 'C', 'D'];
    const isString = (schema) =>
      schema.type === 'string' || (Array.isArray(schema.type) && schema.type.includes('string'));
    const isFreeText = (schema) => !['enum', 'const', 'format', 'pattern'].some((keyword) => !isBlank(schema[keyword]));
    return {
      Schema(schema, { report, location }) {
        if (!isString(schema)) return;
        const declared = schema[CONTENT_CLASS];
        const at = reportOn(schema, location, CONTENT_CLASS, 'type');
        if (!isBlank(declared)) {
          if (!allowed.includes(declared)) {
            report({
              message: `${CONTENT_CLASS} must be ${list(allowed)}${classAAllowed ? '' : ' (A only in the data-plane document)'}; got ${show(declared)}.`,
              location: at,
            });
          }
        } else if (isFreeText(schema)) {
          report({ message: `Free-text string must declare ${CONTENT_CLASS}.`, location: at });
        }
      },
    };
  },

  /* Every media type of a response carries a named example. */
  'example-per-response': () => ({
    Response(response, { report, location }) {
      if (!isObject(response.content)) return;
      for (const [mediaType, media] of Object.entries(response.content)) {
        const examples = isObject(media) ? media.examples : undefined;
        if (isObject(examples) && Object.keys(examples).length > 0) continue;
        const onExamples = isObject(media) && has(media, 'examples');
        report({
          message: `Response must give a named example for ${show(mediaType)}: a non-empty examples map.`,
          location: (onExamples
            ? location.child(['content', mediaType, 'examples'])
            : location.child(['content', mediaType])
          ).key(),
        });
      }
    },
  }),

  /* An enum says whether it can grow, so clients know to render unknowns. */
  'open-enum': () => ({
    Schema(schema, { report, location }) {
      if (isBlank(schema.enum)) return;
      if (typeof schema[OPEN_ENUM] !== 'boolean') {
        report({
          message: `Enum must say whether it can grow: ${OPEN_ENUM}: true or false.`,
          location: reportOn(schema, location, OPEN_ENUM, 'enum'),
        });
      }
    },
  }),

  /* An Enterprise-gated operation documents the 404 it returns when the
   * capability is off. */
  'capability-404': () => ({
    Operation(operation, { report, location }) {
      if (isBlank(operation[CAPABILITY])) return;
      if (!documentsStatus(operation, '404')) {
        report({
          message: `Operation with ${CAPABILITY} must document a 404 response (the capability may be off).`,
          location: reportOn(operation, location, CAPABILITY, 'operationId'),
        });
      }
    },
  }),

  /* Work that outlives the request is idempotent and reports a replay. */
  'starts-work-idempotency': guardedBy({
    marker: 'x-kroker-starts-work',
    header: 'Idempotency-Key',
    status: '409',
  }),

  /* Editable configuration is protected against lost updates. */
  'editable-if-match': guardedBy({ marker: 'x-kroker-editable', header: 'If-Match', status: '412' }),

  /* An operation for person principals only documents the refusal. */
  'person-only': () => ({
    Operation(operation, { report, location, resolve }) {
      if (operation[PRINCIPAL] !== 'person') return;
      const refusal = documentsStatus(operation, '403')
        ? deref(operation.responses['403'], location.source.absoluteRef, resolve)
        : null;
      const content = refusal !== null && isObject(refusal.node.content) ? refusal.node.content : {};
      const { admitsProperty } = createSeeker(resolve);
      const admitted = Object.values(content).some(
        (media) =>
          isObject(media) &&
          isObject(media.schema) &&
          admitsProperty(media.schema, 'code', 'not_a_person', refusal.from),
      );
      if (!admitted) {
        report({
          message: `${PRINCIPAL}: person requires a 403 response whose schema admits code: not_a_person.`,
          location:
            has(operation, 'responses') && has(operation.responses, '403')
              ? location.child(['responses', '403']).key()
              : reportOn(operation, location, PRINCIPAL, 'operationId'),
        });
      }
    },
  }),

  /* Run payloads are unions discriminated on `mode`, never one flat object
   * offering every mode. A union is marked x-kroker-mode-fields: true. */
  'mode-union': () => ({
    Schema(schema, { report, location, resolve }) {
      // A typo'd marker must not silently disable the rule.
      if (has(schema, MODE_FIELDS) && typeof schema[MODE_FIELDS] !== 'boolean') {
        report({
          message: `${MODE_FIELDS} must be a boolean (true or false); got ${show(schema[MODE_FIELDS])}.`,
          location: reportOn(schema, location, MODE_FIELDS),
        });
        return;
      }
      const from = location.source.absoluteRef;
      const { modeSet } = createModeReader(resolve);

      if (schema[MODE_FIELDS] === true) {
        const keyword = Array.isArray(schema.oneOf) ? 'oneOf' : 'anyOf';
        const union = Array.isArray(schema[keyword]) ? schema[keyword] : null;
        if (union === null) {
          report({
            message: `Schema marked ${MODE_FIELDS}: true must be a oneOf (or anyOf) union whose branches each fix mode.`,
            location: reportOn(schema, location, MODE_FIELDS),
          });
          return;
        }
        const fixed = union.map((branch) => singleValue(modeSet(branch, from)));
        const loose = fixed.indexOf(undefined);
        if (union.length < 2) {
          report({
            message: `A union on mode needs at least two branches; ${keyword} has ${union.length}.`,
            location: reportOn(schema, location, keyword),
          });
        } else if (loose !== -1) {
          report({
            message: `Branch ${loose + 1} of the ${keyword} union must fix mode to exactly one literal (const, or a one-element enum).`,
            location: location.child([keyword, loose]).key(),
          });
        } else if (new Set(fixed).size !== fixed.length) {
          report({
            message: `Each branch must fix a different mode value; got ${show(fixed)}.`,
            location: reportOn(schema, location, keyword),
          });
        }
        return;
      }

      const values = modeSet(schema, from);
      if (values !== ANY_VALUE && values.size > 1 && RUN_MODES.some((mode) => values.has(mode))) {
        report({
          message: `Run payload written flat: mode offers ${show([...values])}. Make it a oneOf union that discriminates on mode, marked ${MODE_FIELDS}: true.`,
          location:
            has(schema, 'properties') && has(schema.properties, 'mode')
              ? location.child(['properties', 'mode']).key()
              : location,
        });
      }
    },
  }),

  /* Dropping authentication is explicit, in both directions (constitution V).
   * An operation is public when its own security, else its path item's, is []. */
  'public-explicit': () => ({
    Operation(operation, { report, location, parent }) {
      const declared = has(operation, PUBLIC) ? operation[PUBLIC] : undefined;
      const security = has(operation, 'security')
        ? operation.security
        : has(parent, 'security')
          ? parent.security
          : undefined;
      const isPublic = Array.isArray(security) && security.length === 0;

      if (declared !== undefined && declared !== true) {
        report({
          message: `${PUBLIC} must be exactly true when present.`,
          location: reportOn(operation, location, PUBLIC),
        });
      } else if (isPublic && declared !== true) {
        report({
          message: `security: [] drops authentication: the operation must declare ${PUBLIC}: true.`,
          location: reportOn(operation, location, 'security', 'operationId'),
        });
      } else if (declared === true && !isPublic) {
        report({
          message: `${PUBLIC}: true requires security: [] on the operation; it is secured here.`,
          location: reportOn(operation, location, PUBLIC),
        });
      }
    },
  }),
};

module.exports = () => ({
  id: 'kroker',
  rules: { oas3: rules },
});
