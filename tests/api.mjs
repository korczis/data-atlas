/** The JSON API agrees with the catalogue it is generated from.
 *
 *  dist/api/v1/ is written by tools/build_api.py. These checks re-derive what it
 *  must say from data/catalog.csv independently: every item carries exactly the
 *  allowed keys (so a renamed browsing column cannot slip in under a new name),
 *  every value equals its CSV cell, every country the API lists has its file,
 *  and every path the OpenAPI document promises is a file the build wrote.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadData } from './helpers.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const API = path.join(ROOT, 'dist', 'api', 'v1');

// API key -> CSV column. Written here, not read from the generator, so the two
// are compared rather than copied. The browsing columns (Návštěvy, Unikátních URL,
// Poslední návštěva, Zdroj) are deliberately absent.
const ALLOWED = {
  id: 'ID', name: 'Web', domain: 'Doména', url: 'URL', description: 'Popis',
  country: 'Kód', country_name: 'Země', group: 'Skupina', topic_name: 'Téma',
  topic: 'Téma ID', type: 'Typ', access: 'Přístup', data: 'Data', verified: 'Ověřeno',
};
const KEYS = Object.keys(ALLOWED).sort().join(',');

let pass = 0, fail = 0;
const check = (label, ok, note = '') => {
  if (ok) { pass++; console.log(`✓ ${label}${note ? ' — ' + note : ''}`); }
  else { fail++; console.log(`✗ ${label}${note ? ' — ' + note : ''}`); }
};
const read = rel => JSON.parse(fs.readFileSync(path.join(API, rel), 'utf8'));

if (!fs.existsSync(path.join(API, 'openapi.json'))) {
  console.error('dist/api/v1/openapi.json is missing — run `just build`');
  process.exit(1);
}

const { catalog } = loadData();
if (!catalog.length) {
  console.error('data/catalog.csv parsed to no rows — nothing to compare against');
  process.exit(1);
}

const sources = read('sources.json');
check('sources.json holds every catalogue row', sources.count === catalog.length
  && sources.items.length === catalog.length, `${sources.items.length} of ${catalog.length}`);

const badKeys = sources.items.filter(s => Object.keys(s).sort().join(',') !== KEYS);
check('every item carries exactly the allowed keys', badKeys.length === 0,
  badKeys.length ? `${badKeys[0].id}: ${Object.keys(badKeys[0]).sort().join(',')}` : KEYS);

const byId = Object.fromEntries(catalog.map(r => [r.ID, r]));
const mismatches = [];
for (const s of sources.items) {
  const row = byId[s.id];
  if (!row) { mismatches.push(`${s.id}: not a catalogue id`); continue; }
  for (const [key, column] of Object.entries(ALLOWED)) {
    if (s[key] !== row[column]) mismatches.push(`${s.id}.${key}`);
  }
}
check('every field of every item equals its CSV cell', mismatches.length === 0,
  mismatches.slice(0, 3).join(', '));

const perCountry = {};
for (const r of catalog) perCountry[r['Kód']] = (perCountry[r['Kód']] || 0) + 1;
const countries = read('countries.json');
check('countries.json counts match the catalogue', countries.items.every(c =>
  c.count === (perCountry[c.code] || 0)));
const listed = countries.items.map(c => c.code);
const unlisted = Object.keys(perCountry).filter(code => !listed.includes(code));
check('every catalogue country is listed in countries.json', unlisted.length === 0,
  unlisted.join(', '));

const broken = [];
for (const code of listed) {
  const file = path.join(API, 'countries', `${code}.json`);
  if (!fs.existsSync(file)) { broken.push(`${code}: no file`); continue; }
  const doc = read(`countries/${code}.json`);
  if (doc.code !== code || doc.items.length !== (perCountry[code] || 0)
      || doc.count !== doc.items.length || !doc.items.every(s => s.country === code)) {
    broken.push(`${code}: wrong contents`);
  }
}
check('every listed code has a file carrying exactly its own sources', broken.length === 0,
  broken.length ? broken.join(', ') : `${listed.length} files`);

const coverage = read('coverage.json').coverage;
const total = Object.values(coverage).flatMap(t => Object.values(t)).reduce((a, b) => a + b, 0);
check('coverage cells sum to the catalogue', total === catalog.length, `${total}`);

const spec = read('openapi.json');
check('OpenAPI 3.1 document', spec.openapi === '3.1.0' && spec.info?.version === 'v1');
const missing = Object.keys(spec.paths)
  .flatMap(p => p.includes('{code}') ? listed.map(code => p.replace('{code}', code)) : [p])
  .filter(p => !fs.existsSync(path.join(API, p)));
check('every OpenAPI path, for every code, is a file the build wrote', missing.length === 0,
  missing.join(', '));
const schemaKeys = Object.keys(spec.components?.schemas?.Source?.properties || {}).sort().join(',');
check('the Source schema declares exactly the allowed keys', schemaKeys === KEYS, schemaKeys);
check('every operation names the features it serves', Object.values(spec.paths)
  .every(p => Array.isArray(p.get?.tags) && p.get.tags.length > 0));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
