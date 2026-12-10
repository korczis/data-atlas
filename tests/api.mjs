/** The JSON API agrees with the catalogue it is generated from.
 *
 *  dist/api/v1/ is written by tools/build_api.py. These checks re-derive what it
 *  must say from data/catalog.csv independently, so a generator that drops rows,
 *  mislabels a country or leaks the browsing columns fails here — and every path
 *  the OpenAPI document promises must be a file the build wrote.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadData } from './helpers.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const API = path.join(ROOT, 'dist', 'api', 'v1');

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
const ids = new Set(catalog.map(r => r.ID));
check('every source id is a catalogue id', sources.items.every(s => ids.has(s.id)));
const byId = Object.fromEntries(catalog.map(r => [r.ID, r]));
check('url, access and data match the catalogue', sources.items.every(s =>
  byId[s.id].URL === s.url && byId[s.id]['Přístup'] === s.access && byId[s.id].Data === s.data));
const leaked = ['visits', 'Návštěvy', 'Unikátních URL', 'Poslední návštěva']
  .filter(k => sources.items.some(s => k in s));
check('no browsing column leaks into the API', leaked.length === 0, leaked.join(', '));

const perCountry = {};
for (const r of catalog) perCountry[r['Kód']] = (perCountry[r['Kód']] || 0) + 1;
const countries = read('countries.json');
check('countries.json counts match the catalogue', countries.items.every(c =>
  c.count === (perCountry[c.code] || 0)));
for (const [code, n] of Object.entries(perCountry)) {
  const file = path.join(API, 'countries', `${code}.json`);
  const ok = fs.existsSync(file) && read(`countries/${code}.json`).items.length === n
    && read(`countries/${code}.json`).items.every(s => s.country === code);
  if (!ok) check(`countries/${code}.json carries exactly its ${n} sources`, false);
}
check('every country file carries exactly its own sources',
  Object.keys(perCountry).every(code => fs.existsSync(path.join(API, 'countries', `${code}.json`))));

const coverage = read('coverage.json').coverage;
const total = Object.values(coverage).flatMap(t => Object.values(t)).reduce((a, b) => a + b, 0);
check('coverage cells sum to the catalogue', total === catalog.length, `${total}`);

const spec = read('openapi.json');
check('OpenAPI 3.1 document', spec.openapi === '3.1.0' && spec.info?.version === 'v1');
const sample = Object.keys(perCountry)[0];
const missing = Object.keys(spec.paths)
  .map(p => p.replace('{code}', sample))
  .filter(p => !fs.existsSync(path.join(API, p)));
check('every OpenAPI path is a file the build wrote', missing.length === 0, missing.join(', '));
check('every operation names the features it serves', Object.values(spec.paths)
  .every(p => Array.isArray(p.get?.tags) && p.get.tags.length > 0));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
