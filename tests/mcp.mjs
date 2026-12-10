/** The MCP server, started as a client starts it, answers every tool truthfully.
 *
 *  Spawns `python3 tools/mcp_server.py`, speaks JSON-RPC over stdio (initialize,
 *  notifications/initialized, tools/list, tools/call for every listed tool) and
 *  compares each answer with data/catalog.csv, re-derived here independently.
 *  A tool the server lists but this suite does not call fails the suite.
 */
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadData } from './helpers.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
let pass = 0, fail = 0;
const check = (label, ok, note = '') => {
  if (ok) { pass++; console.log(`✓ ${label}${note ? ' — ' + note : ''}`); }
  else { fail++; console.log(`✗ ${label}${note ? ' — ' + note : ''}`); }
};

const { catalog } = loadData();
if (!catalog.length) { console.error('data/catalog.csv parsed to no rows'); process.exit(1); }

const server = spawn('python3', [path.join(ROOT, 'tools', 'mcp_server.py')],
  { stdio: ['pipe', 'pipe', 'inherit'] });
let buffer = '';
const waiting = new Map();
server.stdout.on('data', chunk => {
  buffer += chunk;
  let nl;
  while ((nl = buffer.indexOf('\n')) >= 0) {
    const msg = JSON.parse(buffer.slice(0, nl));
    buffer = buffer.slice(nl + 1);
    waiting.get(msg.id)?.(msg);
    waiting.delete(msg.id);
  }
});
let nextId = 1;
const send = (method, params) => new Promise((resolve, reject) => {
  const id = nextId++;
  const timer = setTimeout(() => reject(new Error(`${method}: no answer in 10 s`)), 10000);
  waiting.set(id, msg => { clearTimeout(timer); resolve(msg); });
  server.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
});
const call = async (name, args = {}) => (await send('tools/call', { name, arguments: args })).result;

try {
  const init = await send('initialize', { protocolVersion: '2025-06-18', capabilities: {},
    clientInfo: { name: 'tests/mcp.mjs', version: '1' } });
  check('initialize answers with tools capability', !!init.result?.capabilities?.tools,
    init.result?.serverInfo?.name);
  server.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  const tools = (await send('tools/list', {})).result.tools;
  const called = new Set();
  check('every tool names the features it serves', tools.every(t => t._meta?.features?.length));

  const cz = catalog.filter(r => r['Kód'] === 'CZ');
  let r = await call('search_sources', { country: 'CZ', limit: 200 }); called.add('search_sources');
  check('search_sources by country matches the catalogue', r.structuredContent.count === cz.length,
    `${r.structuredContent.count} of ${cz.length}`);
  const open = catalog.filter(x => x['Přístup'] === 'open' && x.Data === 'search').length;
  r = await call('search_sources', { access: 'open', data: 'search', limit: 1 });
  check('search_sources tells open access from open data', r.structuredContent.count === open
    && r.structuredContent.items.length <= 1, `${open} open+search`);

  r = await call('get_country', { code: 'cz' }); called.add('get_country');
  const topics = new Set(cz.map(x => x['Téma ID']));
  check('get_country groups exactly its sources by topic', r.structuredContent.count === cz.length
    && Object.keys(r.structuredContent.topics).length === topics.size);
  r = await call('get_country', { code: 'XX' });
  check('get_country on an unknown code is a tool error, not a crash', r.isError === true);

  r = await call('coverage', {}); called.add('coverage');
  const sum = Object.values(r.structuredContent.topics).reduce((a, b) => a + b, 0);
  check('coverage sums to the catalogue', sum === catalog.length, `${sum}`);
  r = await call('coverage', { country: 'CZ' });
  check('coverage of one country matches its rows', Object.values(r.structuredContent.topics)
    .reduce((a, b) => a + b, 0) === cz.length);

  r = await call('vocabularies'); called.add('vocabularies');
  const access = [...new Set(catalog.map(x => x['Přístup']))].sort();
  check('vocabularies lists the access values in use',
    JSON.stringify(r.structuredContent.access) === JSON.stringify(access));

  const unknown = await send('tools/call', { name: 'nope', arguments: {} });
  check('an unknown tool is a JSON-RPC error', unknown.error?.code === -32602);
  const uncalled = tools.map(t => t.name).filter(n => !called.has(n));
  check('every listed tool was called', uncalled.length === 0, uncalled.join(', '));
} catch (err) {
  check('the server answered', false, err.message);
} finally {
  server.stdin.end();
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exitCode = fail ? 1 : 0;
