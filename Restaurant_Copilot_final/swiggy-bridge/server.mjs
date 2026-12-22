// Swiggy MCP bridge for the Restaurant Demand Copilot dashboard.
// Runs on http://localhost only. Handles Swiggy's OAuth (PKCE) and makes READ-ONLY MCP calls.
// It never calls checkout, place_food_order or book_table: those tools are blocked below.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';

const DIR = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT || 3000);
const BASE = (process.env.SWIGGY_BASE || 'https://mcp.swiggy.com').replace(/\/$/, '');
const REDIRECT = `http://localhost:${PORT}/auth/callback`;
const STORE_FILE = path.join(DIR, '.swiggy-session.json');

// Only these tools can ever be called. Order, checkout and booking tools are not on the list.
const ALLOWED = new Set(['get_addresses', 'search_products', 'search_restaurants', 'update_cart', 'get_cart', 'clear_cart']);

let store = {};
try { store = JSON.parse(fs.readFileSync(STORE_FILE, 'utf8')); } catch { /* first run */ }
const save = () => fs.writeFileSync(STORE_FILE, JSON.stringify(store, null, 2), { mode: 0o600 });
const b64u = (b) => Buffer.from(b).toString('base64url');
let pending = null;

class HttpError extends Error { constructor(status, message) { super(message); this.status = status; } }

// ---------- OAuth ----------
async function clientId() {
  if (store.client_id && store.redirect === REDIRECT) return store.client_id;
  const r = await fetch(`${BASE}/auth/register`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      client_name: 'Move-In Kit prototype',
      redirect_uris: [REDIRECT],
      grant_types: ['authorization_code', 'refresh_token'],
      response_types: ['code'],
      token_endpoint_auth_method: 'none',
      scope: 'mcp:tools'
    })
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || !j.client_id) throw new HttpError(502, 'Client registration failed: ' + JSON.stringify(j).slice(0, 300));
  store.client_id = j.client_id; store.redirect = REDIRECT; save();
  return store.client_id;
}
async function tokenRequest(body) {
  const r = await fetch(`${BASE}/auth/token`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || !j.access_token) throw new HttpError(r.status === 400 ? 401 : 502, 'Token request failed: ' + JSON.stringify(j).slice(0, 300));
  store.tokens = {
    access_token: j.access_token,
    refresh_token: j.refresh_token || (store.tokens && store.tokens.refresh_token),
    expires_at: Date.now() + (Number(j.expires_in) || 3600) * 1000
  };
  save();
}
async function accessToken() {
  const t = store.tokens;
  if (!t) throw new HttpError(401, 'Not connected. Click "Connect Swiggy" first.');
  if (t.expires_at - 60000 > Date.now()) return t.access_token;
  if (!t.refresh_token) { store.tokens = null; save(); throw new HttpError(401, 'Session expired. Connect again.'); }
  try { await tokenRequest({ grant_type: 'refresh_token', refresh_token: t.refresh_token, client_id: store.client_id }); }
  catch { store.tokens = null; save(); throw new HttpError(401, 'Session expired. Connect again.'); }
  return store.tokens.access_token;
}

// ---------- MCP ----------
async function withClient(server, fn) {
  const token = await accessToken();
  const transport = new StreamableHTTPClientTransport(new URL(`${BASE}/${server}`), { requestInit: { headers: { Authorization: `Bearer ${token}` } } });
  const client = new Client({ name: 'move-in-kit-prototype', version: '0.1.0' });
  await client.connect(transport);
  try { return await fn(client); } finally { try { await client.close(); } catch { /* ignore */ } }
}
function structured(r) {
  if (r && r.structuredContent) return r.structuredContent;
  const text = r && Array.isArray(r.content) && r.content[0] && r.content[0].text;
  try { return JSON.parse(text); } catch { return { text }; }
}
async function call(client, server, calls, name, args, summarize) {
  if (!ALLOWED.has(name)) throw new Error(`Tool ${name} is blocked in this prototype`);
  const t0 = Date.now();
  let r;
  try { r = await client.callTool({ name, arguments: args }); }
  catch (e) { calls.push({ server, tool: name, ms: Date.now() - t0, error: String(e.message || e) }); throw e; }
  const sc = structured(r);
  if (r.isError) {
    const msg = String((sc && (sc.error && sc.error.message || sc.message || sc.text)) || 'tool error');
    calls.push({ server, tool: name, ms: Date.now() - t0, error: msg });
    throw new Error(msg);
  }
  calls.push({ server, tool: name, ms: Date.now() - t0, summary: summarize ? summarize(sc) : '' });
  return sc;
}

// Field names are read defensively. If a mapping is wrong, the raw response is shown in the page.
const listFrom = (sc) => {
  if (Array.isArray(sc)) return sc;
  if (!sc || typeof sc !== 'object') return [];
  for (const k of ['products', 'items', 'results', 'restaurants', 'data']) if (Array.isArray(sc[k])) return sc[k];
  return [];
};
const num = (x) => {
  const v = x && typeof x === 'object' ? (x.offerPrice ?? x.value ?? x.amount) : x;
  const n = Number(v);
  return Number.isFinite(n) && n > 0 ? n : null;
};
function toItem(sc) {
  const p = listFrom(sc)[0];
  if (!p) return { found: false };
  const v = (Array.isArray(p.variations) && p.variations[0]) || p;
  const price = [v.price, v.offerPrice, v.finalPrice, v.sellingPrice, v.mrp, p.price].map(num).find((x) => x);
  const name = v.displayName || v.name || p.displayName || p.name || p.title || null;
  return { found: !!(name && price), n: name, p: price || null, spinId: v.spinId || p.spinId || null, skuId: v.skuId || p.skuId || null };
}
const defaultAddressId = (sc) => (sc && sc.resolution && sc.resolution.defaultAddressId) || (listFrom(sc && sc.addresses ? { addresses: sc.addresses } : sc)[0] || {}).id || (sc && sc.addresses && sc.addresses[0] && sc.addresses[0].id) || null;
const chunk = (a, n) => { const o = []; for (let i = 0; i < a.length; i += n) o.push(a.slice(i, i + n)); return o; };

async function kit(body) {
  const items = Array.isArray(body.items) ? body.items.slice(0, 20) : [];
  const calls = [];
  const out = { items: {}, calls, restaurants: [], raw: '', address: '' };
  await withClient('im', async (im) => {
    const a = await call(im, 'Instamart', calls, 'get_addresses', {}, (sc) => `${(sc && sc.addresses && sc.addresses.length) || 0} saved address(es)`);
    const addressId = defaultAddressId(a);
    if (!addressId) throw new HttpError(400, 'No saved Swiggy address found. Add one in the Swiggy app first.');
    out.address = 'your default Swiggy address';
    out.addressId = addressId;
    for (const group of chunk(items, 4)) {
      await Promise.all(group.map(async (it) => {
        try {
          const sc = await call(im, 'Instamart', calls, 'search_products', { addressId, query: String(it.query).slice(0, 60) }, (s) => `"${it.query}": ${listFrom(s).length} result(s)`);
          if (!out.raw) out.raw = JSON.stringify(sc, null, 2).slice(0, 4000);
          out.items[it.id] = toItem(sc);
        } catch { out.items[it.id] = { found: false }; }
      }));
    }
  });
  try {
    await withClient('food', async (food) => {
      const a = await call(food, 'Food', calls, 'get_addresses', {}, () => 'ok');
      const addressId = defaultAddressId(a);
      if (!addressId) return;
      const q = body.diet === 'veg' ? 'veg thali' : 'chicken thali';
      const sc = await call(food, 'Food', calls, 'search_restaurants', { addressId, query: q }, (s) => `"${q}": ${listFrom(s).length} restaurant(s)`);
      out.restaurants = listFrom(sc).slice(0, 4).map((r) => r.name || r.displayName || r.title).filter(Boolean);
    });
  } catch (e) { out.foodError = String(e.message || e).slice(0, 200); }
  return out;
}

async function cartCheck(body) {
  const items = (Array.isArray(body.items) ? body.items : []).filter((i) => i && i.spinId && i.skuId).slice(0, 25).map((i) => ({ spinId: i.spinId, skuId: i.skuId, quantity: 1 }));
  if (!items.length || !body.addressId) throw new HttpError(400, 'Nothing to check. Run a live search first.');
  const calls = [];
  let bill = null;
  await withClient('im', async (im) => {
    try {
      await call(im, 'Instamart', calls, 'update_cart', { selectedAddressId: body.addressId, items }, () => `${items.length} item(s)`);
      const c = await call(im, 'Instamart', calls, 'get_cart', {}, () => 'bill read');
      const toPay = c && c.billBreakdown && c.billBreakdown.toPay && c.billBreakdown.toPay.value;
      bill = {
        toPay: num(toPay),
        addressWarning: (c && c.addressWarning) || null,
        cartWarning: (c && c.cartWarning) || null,
        unserviceable: (c && c.unserviceableItems && c.unserviceableItems.length) || 0
      };
    } finally {
      try { await call(im, 'Instamart', calls, 'clear_cart', {}, () => 'cart cleared'); } catch { /* ignore */ }
    }
  });
  return { bill, calls };
}

// ---------- HTTP ----------
const send = (res, code, obj) => { res.writeHead(code, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj)); };
const readBody = (req) => new Promise((resolve, reject) => {
  let d = '';
  req.on('data', (c) => { d += c; if (d.length > 1e6) { req.destroy(); reject(new Error('too large')); } });
  req.on('end', () => { try { resolve(d ? JSON.parse(d) : {}); } catch { reject(new HttpError(400, 'Bad JSON')); } });
});

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);
  try {
    if (req.method === 'GET' && (url.pathname === '/' || url.pathname === '/index.html')) {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      return res.end(`<!DOCTYPE html><meta charset="utf-8"><title>Swiggy bridge</title><body style="font-family:system-ui;max-width:560px;margin:40px auto;line-height:1.5">
<h2>Swiggy MCP bridge</h2>
<p>Status: <b>${store.tokens ? 'connected' : 'not connected'}</b></p>
${store.tokens ? '<p>Go back to the Streamlit dashboard and open the Swiggy MCP tab.</p>' : '<p><a href="/auth/login">Connect Swiggy</a> (phone number and OTP on Swiggy\'s page).</p>'}
<p style="color:#666">Read-only: searches only. Checkout, ordering and table booking are blocked.</p></body>`);
    }
    if (req.method === 'GET' && url.pathname === '/auth/login') {
      const cid = await clientId();
      const verifier = b64u(crypto.randomBytes(32));
      const challenge = b64u(crypto.createHash('sha256').update(verifier).digest());
      const state = b64u(crypto.randomBytes(16));
      pending = { verifier, state };
      const u = new URL(`${BASE}/auth/authorize`);
      u.search = new URLSearchParams({ response_type: 'code', client_id: cid, redirect_uri: REDIRECT, code_challenge: challenge, code_challenge_method: 'S256', state, scope: 'mcp:tools' }).toString();
      res.writeHead(302, { Location: u.toString() });
      return res.end();
    }
    if (req.method === 'GET' && url.pathname === '/auth/callback') {
      const code = url.searchParams.get('code');
      if (!pending || url.searchParams.get('state') !== pending.state || !code) throw new HttpError(400, 'Login failed: state mismatch or missing code. Start again from the page.');
      const { verifier } = pending; pending = null;
      await tokenRequest({ grant_type: 'authorization_code', code, code_verifier: verifier, redirect_uri: REDIRECT, client_id: store.client_id });
      res.writeHead(302, { Location: '/' });
      return res.end();
    }
    if (req.method === 'GET' && url.pathname === '/api/status') return send(res, 200, { loggedIn: !!store.tokens });
    if (req.method === 'POST' && url.pathname === '/api/logout') {
      try { if (store.tokens) await fetch(`${BASE}/auth/logout`, { method: 'POST', headers: { Authorization: `Bearer ${store.tokens.access_token}` } }); } catch { /* ignore */ }
      store.tokens = null; save();
      return send(res, 200, { loggedIn: false });
    }
    if (req.method === 'POST' && url.pathname === '/api/kit') return send(res, 200, await kit(await readBody(req)));
    if (req.method === 'POST' && url.pathname === '/api/cart') return send(res, 200, await cartCheck(await readBody(req)));
    send(res, 404, { error: 'Not found' });
  } catch (e) {
    const status = e.status || 500;
    if (url.pathname.startsWith('/auth/') && req.method === 'GET') { res.writeHead(status, { 'content-type': 'text/plain; charset=utf-8' }); return res.end(String(e.message || e)); }
    send(res, status, { error: String(e.message || e) });
  }
});
server.listen(PORT, '127.0.0.1', () => {
  console.log(`Move-In Kit running at http://localhost:${PORT}`);
  console.log(`Swiggy MCP base: ${BASE}`);
});
