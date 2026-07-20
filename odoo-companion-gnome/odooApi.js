// Odoo Companion (GNOME Shell) — minimal JSON-RPC client.
//
// Mirrors the browser extension's background.js jsonRpc()/authenticate()/
// execObjectKw() against Odoo's stateless external API (/jsonrpc ->
// common.authenticate + object.execute_kw) — the same path Odoo's own
// XML-RPC/JSON-RPC integrations use, and the same one that lets an Odoo
// API key stand in for a real password (independently revocable, and
// works with 2FA-enabled accounts, since the interactive cookie-login path
// Odoo would otherwise use can't get past a 2FA challenge non-interactively).
//
// Every request goes straight from this machine to the Odoo URL the user
// configures — there is no middleman server, and nothing is ever sent
// anywhere else.

import Soup from 'gi://Soup';
import GLib from 'gi://GLib';

const session = new Soup.Session();
session.timeout = 20; // seconds

// Odoo 19 renamed type='json' to type='jsonrpc' and added a new
// Json2Dispatcher alongside the original one. Sending 'application/json-rpc'
// for v19+ ensures the request is routed to the JsonRPCDispatcher instead.
// Cached per-URL after the first successful version probe.
const versionCache = new Map();

function jsonRpc(odooUrl, route, params) {
  return new Promise((resolve, reject) => {
    let message;
    try {
      message = Soup.Message.new('POST', `${odooUrl}${route}`);
    } catch (e) {
      reject(new Error(`Invalid Odoo URL: ${odooUrl}`));
      return;
    }
    if (!message) {
      reject(new Error(`Invalid Odoo URL: ${odooUrl}`));
      return;
    }
    const majorVersion = parseInt(String(versionCache.get(odooUrl) || '').split('.')[0], 10) || 0;
    const contentType = majorVersion >= 19 ? 'application/json-rpc' : 'application/json';
    const body = JSON.stringify({ jsonrpc: '2.0', method: 'call', params });
    message.set_request_body_from_bytes(contentType, new GLib.Bytes(new TextEncoder().encode(body)));

    session.send_and_read_async(message, GLib.PRIORITY_DEFAULT, null, (_session, result) => {
      let bytes;
      try {
        bytes = session.send_and_read_finish(result);
      } catch (e) {
        reject(new Error(`Could not reach ${odooUrl}: ${e.message}`));
        return;
      }
      const text = new TextDecoder().decode(bytes.get_data() ?? new Uint8Array());
      let data;
      try {
        data = JSON.parse(text);
      } catch (e) {
        reject(
          new Error(
            `Odoo returned a non-JSON response (HTTP ${message.get_status()}). The server may be down, behind a login wall, or returning an error page.`
          )
        );
        return;
      }
      if (data.error) {
        const err = new Error(data.error.data?.message || data.error.message || 'Odoo RPC error');
        err.name2 = data.error.data?.name || '';
        reject(err);
        return;
      }
      resolve(data.result);
    });
  });
}

export async function fetchOdooVersion(odooUrl) {
  const version = await jsonRpc(odooUrl, '/jsonrpc', { service: 'common', method: 'version', args: [] });
  const serverVersion = version?.server_version || null;
  if (serverVersion) {
    versionCache.set(odooUrl, serverVersion);
  }
  return serverVersion;
}

export async function authenticate(odooUrl, db, login, secret) {
  try {
    await fetchOdooVersion(odooUrl);
  } catch {
    // Non-fatal — version is only used to pick a Content-Type header.
  }
  const uid = await jsonRpc(odooUrl, '/jsonrpc', {
    service: 'common',
    method: 'authenticate',
    args: [db, login, secret, {}],
  });
  if (!uid) {
    throw new Error('Invalid database, username, or password/API key');
  }
  const [userRow] = await execObjectKw(odooUrl, db, uid, secret, 'res.users', 'read', [[uid], ['partner_id']]);
  const partnerId = userRow?.partner_id ? userRow.partner_id[0] : null;
  return { uid, partnerId };
}

export function execObjectKw(odooUrl, db, uid, secret, model, method, args, kwargs = {}) {
  return jsonRpc(odooUrl, '/jsonrpc', {
    service: 'object',
    method: 'execute_kw',
    args: [db, uid, secret, model, method, args, kwargs],
  });
}
