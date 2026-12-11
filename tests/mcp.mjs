/** The MCP server, started as a client starts it, answers every tool truthfully.
 *
 *  Spawns `python3 tools/mcp_server.py`, speaks JSON-RPC over stdio (initialize,
 *  notifications/initialized, tools/list, tools/call for every listed tool) and
 *  compares each answer with data/catalog.csv, re-derived here independently.
 *  A tool the server lists but this suite does not call fails the suite, and so
 *  does a server that dies on a malformed request or under a non-UTF-8 locale.
 */
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadData } from './helpers.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PROTOCOL = '2025-06-18';
let pass = 0, fail = 0;
const check = (label, ok, note = '') => {
  if (ok) { pass++; console.log(`✓ ${label}${note ? ' — ' + note : ''}`); }
  else { fail++; console.log(`✗ ${label}${note ? ' — ' + note : ''}`); }
};

const { catalog } = loadData();
if (!catalog.length) { console.error('data/catalog.csv parsed to no rows'); process.exit(1); }

/** One server process and a promise-per-request client over its stdio. */
function start(env = process.env) {
  const proc = spawn('python3', [path.join(ROOT, 'tools', 'mcp_server.py')],
    { stdio: ['pipe', 'pipe', 'pipe'], env });
  proc.stdout.setEncoding('utf8');
  proc.stderr.setEncoding('utf8');
  let buffer = '', stderr = '', exited = null;
  const waiting = new Map();
  proc.stderr.on('data', d => { stderr += d; });
  proc.on('exit', code => {
    exited = code;
    for (const reject of [...waiting.values()].map(w => w.reject)) {
      reject(new Error(`server exited (${code}): ${stderr.trim().split('\n').pop() || ''}`));
    }
    waiting.clear();
  });
  proc.stdout.on('data', chunk => {
    buffer += chunk;
    let nl;
    while ((nl = buffer.indexOf('\n')) >= 0) {
      const msg = JSON.parse(buffer.slice(0, nl));
      buffer = buffer.slice(nl + 1);
      const key = msg.id === null ? 'null' : msg.id;
      waiting.get(key)?.resolve(msg);
      waiting.delete(key);
    }
  });
  let nextId = 1;
  const expect = (key, label) => new Promise((resolve, reject) => {
    if (exited !== null) { reject(new Error(`server already exited (${exited})`)); return; }
    const timer = setTimeout(() => reject(new Error(`${label}: no answer in 10 s`)), 10000);
    waiting.set(key, {
      resolve: msg => { clearTimeout(timer); resolve(msg); },
      reject: err => { clearTimeout(timer); reject(err); },
    });
  });
  const send = (method, params) => {
    const id = nextId++;
    const answer = expect(id, method);
    proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
    return answer;
  };
  /** A raw line whose answer carries id null (a request the server cannot attribute). */
  const raw = line => {
    const answer = expect('null', 'raw line');
    proc.stdin.write(line + '\n');
    return answer;
  };
  const call = async (name, args = {}) =>
    (await send('tools/call', { name, arguments: args })).result;
  const alive = async () => (await send('ping', {})).result !== undefined;
  return { proc, send, raw, call, alive, stop: () => proc.stdin.end() };
}

const server = start();
try {
  const init = await server.send('initialize', { protocolVersion: PROTOCOL, capabilities: {},
    clientInfo: { name: 'tests/mcp.mjs', version: '1' } });
  check('initialize answers with tools capability', !!init.result?.capabilities?.tools,
    init.result?.serverInfo?.name);
  check('initialize answers the protocol version asked for',
    init.result?.protocolVersion === PROTOCOL, init.result?.protocolVersion);
  server.proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' })
    + '\n');

  const tools = (await server.send('tools/list', {})).result?.tools || [];
  if (!tools.length) {
    // Without this every "for every tool" check below would pass over nothing.
    check('tools/list lists at least one tool', false, 'the server lists no tools');
    throw new Error('no tools to call');
  }
  check('tools/list lists at least one tool', true, `${tools.length}`);
  const called = new Set();
  check('every tool names the features it serves', tools.every(t => t._meta?.features?.length));

  const cz = catalog.filter(r => r['Kód'] === 'CZ');
  let r = await server.call('search_sources', { country: 'CZ', limit: 200 });
  called.add('search_sources');
  check('search_sources by country matches the catalogue', r.structuredContent.count === cz.length,
    `${r.structuredContent.count} of ${cz.length}`);
  const open = catalog.filter(x => x['Přístup'] === 'open' && x.Data === 'search').length;
  r = await server.call('search_sources', { access: 'open', data: 'search', limit: 1 });
  check('search_sources tells open access from open data', r.structuredContent.count === open
    && r.structuredContent.items.length <= 1, `${open} open+search`);

  r = await server.call('get_country', { code: 'cz' }); called.add('get_country');
  const topics = new Set(cz.map(x => x['Téma ID']));
  check('get_country groups exactly its sources by topic', r.structuredContent.count === cz.length
    && Object.keys(r.structuredContent.topics).length === topics.size);
  const accented = cz.map(x => x.Web).filter(w => /[^\x00-\x7f]/.test(w));
  const names = new Set(Object.values(r.structuredContent.topics).flat().map(s => s.name));
  check('non-ASCII names round-trip intact', accented.length > 0
    && accented.every(w => names.has(w)), accented[0]);
  r = await server.call('get_country', { code: 'XX' });
  check('get_country on an unknown code is a tool error, not a crash', r.isError === true);

  r = await server.call('coverage', {}); called.add('coverage');
  const sum = Object.values(r.structuredContent.topics).reduce((a, b) => a + b, 0);
  check('coverage sums to the catalogue', sum === catalog.length, `${sum}`);
  r = await server.call('coverage', { country: 'CZ' });
  check('coverage of one country matches its rows', Object.values(r.structuredContent.topics)
    .reduce((a, b) => a + b, 0) === cz.length);

  r = await server.call('vocabularies'); called.add('vocabularies');
  const access = [...new Set(catalog.map(x => x['Přístup']))].sort();
  check('vocabularies lists the access values in use',
    JSON.stringify(r.structuredContent.access) === JSON.stringify(access));

  const unknown = await server.send('tools/call', { name: 'nope', arguments: {} });
  check('an unknown tool is a JSON-RPC error', unknown.error?.code === -32602);
  const uncalled = tools.map(t => t.name).filter(n => !called.has(n));
  check('every listed tool was called', uncalled.length === 0, uncalled.join(', '));

  // Malformed requests: each must be answered, and the server must still answer a ping.
  r = await server.call('get_country', { code: 123 });
  check('get_country {code:123} is a tool error and the server lives',
    r.isError === true && await server.alive(), r.content?.[0]?.text);
  r = await server.call('search_sources', { text: null });
  check('search_sources {text:null} is a tool error and the server lives',
    r.isError === true && await server.alive(), r.content?.[0]?.text);
  let m = await server.raw(JSON.stringify([{ jsonrpc: '2.0', id: 99, method: 'ping' }]));
  check('a JSON array line is -32600 and the server lives',
    m.error?.code === -32600 && await server.alive());
  m = await server.send('tools/call', ['x']);
  check('params ["x"] is -32602 and the server lives',
    m.error?.code === -32602 && await server.alive());
} catch (err) {
  check('the server answered', false, err.message);
} finally {
  server.stop();
}

// The locale must not decide the encoding of the protocol.
const latin = start({ ...process.env, LC_ALL: 'en_US.ISO8859-1', LANG: 'en_US.ISO8859-1',
  PYTHONIOENCODING: '', PYTHONUTF8: '0' });
try {
  await latin.send('initialize', { protocolVersion: PROTOCOL, capabilities: {},
    clientInfo: { name: 'tests/mcp.mjs latin-1', version: '1' } });
  const r = await latin.call('get_country', { code: 'cz' });
  const names = Object.values(r.structuredContent?.topics || {}).flat().map(s => s.name);
  check('under a Latin-1 locale get_country cz still answers in UTF-8',
    names.some(n => n.includes('Č')), names.find(n => n.includes('Č')));
} catch (err) {
  check('under a Latin-1 locale get_country cz still answers in UTF-8', false, err.message);
} finally {
  latin.stop();
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exitCode = fail ? 1 : 0;
