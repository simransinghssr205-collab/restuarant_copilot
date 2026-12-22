// Mock of Swiggy OAuth + MCP, for testing server.mjs without a real account. Response shapes are GUESSES.
import http from 'node:http';
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { ListToolsRequestSchema, CallToolRequestSchema } from '@modelcontextprotocol/sdk/types.js';

const PORT = 4010;
const seen = [];
function makeServer(kind) {
  const s = new Server({ name: 'mock-' + kind, version: '1' }, { capabilities: { tools: {} } });
  const tools = kind === 'im'
    ? ['get_addresses', 'search_products', 'update_cart', 'get_cart', 'clear_cart', 'checkout']
    : ['get_addresses', 'search_restaurants', 'place_food_order'];
  s.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: tools.map((name) => ({ name, description: name, inputSchema: { type: 'object' } })) }));
  s.setRequestHandler(CallToolRequestSchema, async ({ params }) => {
    seen.push(kind + ':' + params.name);
    const a = params.arguments || {};
    let sc;
    if (params.name === 'get_addresses') sc = { addresses: [{ id: 'addr-1', label: 'Home' }], resolution: { defaultAddressId: 'addr-1' } };
    else if (params.name === 'search_products') {
      if (a.query === 'poha') sc = { products: [] };
      else sc = { products: [{ name: 'Mock ' + a.query, variations: [{ spinId: 'spin-' + a.query, skuId: 'sku-' + a.query, displayName: 'Mock ' + a.query + ' 1 pc', price: { offerPrice: 100 + a.query.length * 10 } }] }] };
    } else if (params.name === 'search_restaurants') sc = { restaurants: [{ name: 'Mock Tiffin House' }, { name: 'Mock Bowl Co' }] };
    else if (params.name === 'get_cart') sc = { billBreakdown: { toPay: { value: 1234 } }, unserviceableItems: [] };
    else sc = { ok: true };
    return { content: [{ type: 'text', text: 'summary' }], structuredContent: sc };
  });
  return s;
}
const readJson = (req) => new Promise((r) => { let d = ''; req.on('data', (c) => d += c); req.on('end', () => r(d ? JSON.parse(d) : undefined)); });
http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/auth/register') { res.writeHead(200, { 'content-type': 'application/json' }); return res.end(JSON.stringify({ client_id: 'mock-client' })); }
  if (u.pathname === '/auth/authorize') { const r = new URL(u.searchParams.get('redirect_uri')); r.searchParams.set('code', 'abc'); r.searchParams.set('state', u.searchParams.get('state')); res.writeHead(302, { Location: r.toString() }); return res.end(); }
  if (u.pathname === '/auth/token') { const b = await readJson(req); seen.push('token:' + b.grant_type); res.writeHead(200, { 'content-type': 'application/json' }); return res.end(JSON.stringify({ access_token: 'tok-' + Date.now(), refresh_token: 'ref', token_type: 'Bearer', expires_in: 432000, scope: 'mcp:tools' })); }
  if (u.pathname === '/seen') { res.writeHead(200, { 'content-type': 'application/json' }); return res.end(JSON.stringify(seen)); }
  if (u.pathname === '/im' || u.pathname === '/food') {
    if (!/^Bearer tok-/.test(req.headers.authorization || '')) { res.writeHead(401); return res.end(); }
    const body = await readJson(req);
    const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined });
    const srv = makeServer(u.pathname.slice(1));
    res.on('close', () => { transport.close(); srv.close(); });
    await srv.connect(transport);
    return transport.handleRequest(req, res, body);
  }
  res.writeHead(404); res.end();
}).listen(PORT, () => console.log('mock swiggy on ' + PORT));
