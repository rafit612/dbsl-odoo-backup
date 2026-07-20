// Odoo Companion (GNOME Shell) — credential storage via libsecret.
//
// Unlike the browser extension (which has no choice but plaintext
// chrome.storage.local), a GNOME Shell extension can use libsecret to store
// the Odoo password/API key in the user's system keyring (GNOME Keyring /
// KWallet via the Secret Service API), which IS encrypted at rest and
// unlocked only alongside the user's own login session. Only the
// non-secret connection details (URL, database, username) live in
// GSettings/dconf; the password/API key never does.

import Secret from 'gi://Secret';

const SCHEMA = new Secret.Schema('com.dotbdsolutions.OdooCompanion', Secret.SchemaFlags.NONE, {
  login: Secret.SchemaAttributeType.STRING,
});

export function storeSecret(login, secret) {
  return new Promise((resolve, reject) => {
    Secret.password_store(
      SCHEMA,
      { login },
      Secret.COLLECTION_DEFAULT,
      'Odoo Companion — Odoo password/API key',
      secret,
      null,
      (_source, result) => {
        try {
          Secret.password_store_finish(result);
          resolve();
        } catch (e) {
          reject(e);
        }
      }
    );
  });
}

export function lookupSecret(login) {
  return new Promise((resolve, reject) => {
    if (!login) {
      resolve(null);
      return;
    }
    Secret.password_lookup(SCHEMA, { login }, null, (_source, result) => {
      try {
        resolve(Secret.password_lookup_finish(result));
      } catch (e) {
        reject(e);
      }
    });
  });
}

export function clearSecret(login) {
  return new Promise((resolve, reject) => {
    Secret.password_clear(SCHEMA, { login }, null, (_source, result) => {
      try {
        Secret.password_clear_finish(result);
        resolve();
      } catch (e) {
        reject(e);
      }
    });
  });
}
