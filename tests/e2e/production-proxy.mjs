/** The e2e suite against production: a path-prefix proxy, not a copy.
 *
 *  The specs navigate by absolute path (`page.goto('/cz/')`) and the site lives
 *  under a project prefix (`/data-atlas/`), so a production `baseURL` would send
 *  every `goto` to the host's root. Instead `playwright.config.mjs` starts this
 *  server on the usual local port when `E2E_PRODUCTION` is set, and every request
 *  is answered with the bytes production serves for the same path — status,
 *  content type and body, fetched live, nothing cached, nothing read from
 *  `dist/`. A redirect to the site is rewritten to stay on the proxy.
 *
 *  The production URL is `homepage` in package.json, never typed here.
 */
import http from 'node:http'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const ORIGIN = new URL(JSON.parse(readFileSync(path.join(ROOT, 'package.json'), 'utf8')).homepage)
const PORT = Number(process.env.E2E_PORT || 8123)

const server = http.createServer(async (req, res) => {
  // Only paths under the site: `..` or a leading `//` would resolve above the prefix
  // and measure another site. Browsers normalise both away; a raw client gets a 400.
  if (req.url.startsWith('//') || /(^|\/)\.\.?(\/|$|\?)/.test(req.url.split('?')[0] + '/')) {
    res.writeHead(400, { 'content-type': 'text/plain' })
    res.end(`production-proxy: refused a path outside the site: ${req.url}\n`)
    return
  }
  const target = new URL(req.url.replace(/^\//, ''), ORIGIN)
  try {
    const upstream = await fetch(target, { redirect: 'manual', cache: 'no-store' })
    const headers = {}
    const type = upstream.headers.get('content-type')
    if (type) headers['content-type'] = type
    const location = upstream.headers.get('location')
    if (location) {
      const to = new URL(location, target)
      const site = ORIGIN.href.replace(/\/$/, '')
      headers.location = to.href === site || to.href.startsWith(ORIGIN.href)
        ? '/' + to.href.slice(ORIGIN.href.length)
        : to.href
    }
    res.writeHead(upstream.status, headers)
    res.end(Buffer.from(await upstream.arrayBuffer()))
  } catch (err) {
    res.writeHead(502, { 'content-type': 'text/plain' })
    res.end(`production-proxy: ${target.href}: ${err.message}\n`)
  }
})

server.listen(PORT, '127.0.0.1', () => {
  console.log(`production-proxy: http://127.0.0.1:${PORT}/ -> ${ORIGIN.href}`)
})
