// Odoo Companion (GNOME Shell) — preferences window.
//
// The Odoo URL/database/username/poll-interval/mute toggles are plain
// GSettings (dconf) — fine, none of that is sensitive. The password/API
// key is deliberately NOT a GSettings key: it's written straight to the
// system keyring via libsecret (secrets.js) so it's encrypted at rest,
// unlike dconf's plain-text-equivalent storage.

import Adw from 'gi://Adw';
import Gtk from 'gi://Gtk';
import GLib from 'gi://GLib';

import { authenticate } from './odooApi.js';
import { storeSecret, lookupSecret } from './secrets.js';

// GNOME 49+ runs extension prefs in a separate `org.gnome.Shell.Extensions`
// service process that no longer registers the old
// resource:///org/gnome/shell/extensions/extension.js path — it only has
// resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js. Try the new
// path first and fall back to the pre-49 path so this keeps working on
// GNOME 45-48 too.
let ExtensionPreferences;
try {
  ({ ExtensionPreferences } = await import(
    'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js'
  ));
} catch {
  ({ ExtensionPreferences } = await import(
    'resource:///org/gnome/shell/extensions/extension.js'
  ));
}

export default class OdooCompanionPreferences extends ExtensionPreferences {
  fillPreferencesWindow(window) {
    const settings = this.getSettings();

    const page = new Adw.PreferencesPage();
    window.add(page);

    const connectionGroup = new Adw.PreferencesGroup({ title: 'Odoo Connection' });
    page.add(connectionGroup);

    const urlRow = new Adw.EntryRow({ title: 'Odoo base URL' });
    urlRow.set_text(settings.get_string('odoo-url'));
    urlRow.connect('notify::text', () => settings.set_string('odoo-url', urlRow.get_text().replace(/\/+$/, '')));
    connectionGroup.add(urlRow);

    const dbRow = new Adw.EntryRow({ title: 'Database name' });
    dbRow.set_text(settings.get_string('db'));
    dbRow.connect('notify::text', () => settings.set_string('db', dbRow.get_text()));
    connectionGroup.add(dbRow);

    const loginRow = new Adw.EntryRow({ title: 'Username / email' });
    loginRow.set_text(settings.get_string('login'));
    connectionGroup.add(loginRow);

    const passwordRow = new Adw.PasswordEntryRow({ title: 'Password or API key' });
    connectionGroup.add(passwordRow);

    // Pre-fill the password field from the keyring if one's already saved
    // for whatever login is currently configured.
    lookupSecret(settings.get_string('login'))
      .then((secret) => {
        if (secret) passwordRow.set_text(secret);
      })
      .catch(() => {});

    const statusRow = new Adw.ActionRow({ title: 'Status', subtitle: 'Not tested yet' });
    connectionGroup.add(statusRow);

    const testButton = new Gtk.Button({ label: 'Test login', valign: Gtk.Align.CENTER });
    const saveButton = new Gtk.Button({
      label: 'Save',
      valign: Gtk.Align.CENTER,
      css_classes: ['suggested-action'],
    });
    const buttonBox = new Gtk.Box({ spacing: 8, halign: Gtk.Align.END, margin_top: 12 });
    buttonBox.append(testButton);
    buttonBox.append(saveButton);
    connectionGroup.add(buttonBox);

    const doTest = async () => {
      statusRow.set_subtitle('Testing…');
      const odooUrl = urlRow.get_text().trim().replace(/\/+$/, '');
      const db = dbRow.get_text().trim();
      const login = loginRow.get_text().trim();
      const secret = passwordRow.get_text();
      if (!odooUrl || !db || !login || !secret) {
        statusRow.set_subtitle('Fill in URL, database, username and password/API key first.');
        return false;
      }
      try {
        const { uid } = await authenticate(odooUrl, db, login, secret);
        statusRow.set_subtitle(`Login OK (uid ${uid}).`);
        return true;
      } catch (err) {
        statusRow.set_subtitle(`Login failed: ${err.message}`);
        return false;
      }
    };

    testButton.connect('clicked', () => {
      doTest();
    });

    saveButton.connect('clicked', async () => {
      const ok = await doTest();
      if (!ok) return;
      settings.set_string('odoo-url', urlRow.get_text().trim().replace(/\/+$/, ''));
      settings.set_string('db', dbRow.get_text().trim());
      settings.set_string('login', loginRow.get_text().trim());
      try {
        await storeSecret(loginRow.get_text().trim(), passwordRow.get_text());
        statusRow.set_subtitle('Saved.');
      } catch (err) {
        statusRow.set_subtitle(`Saved settings, but could not store the password in the keyring: ${err.message}`);
      }
    });

    const pollGroup = new Adw.PreferencesGroup({ title: 'Polling' });
    page.add(pollGroup);
    const pollRow = new Adw.SpinRow({
      title: 'Poll every (minutes)',
      adjustment: new Gtk.Adjustment({ lower: 1, upper: 60, step_increment: 1 }),
    });
    pollRow.set_value(settings.get_int('poll-minutes'));
    pollRow.connect('notify::value', () => settings.set_int('poll-minutes', pollRow.get_value()));
    pollGroup.add(pollRow);

    const muteGroup = new Adw.PreferencesGroup({ title: 'Mute notification categories' });
    page.add(muteGroup);
    for (const [key, title] of [
      ['mute-inbox', 'Inbox (mentions, assignments, follower updates)'],
      ['mute-channels', 'Discuss chats & channels'],
      ['mute-calls', 'Discuss voice/video calls'],
      ['mute-attendance', 'No-check-in reminder'],
    ]) {
      const row = new Adw.SwitchRow({ title });
      row.set_active(settings.get_boolean(key));
      row.connect('notify::active', () => settings.set_boolean(key, row.get_active()));
      muteGroup.add(row);
    }

    const aboutGroup = new Adw.PreferencesGroup();
    page.add(aboutGroup);
    aboutGroup.add(
      new Adw.ActionRow({
        title: 'Odoo Companion',
        subtitle:
          'Developed by Rafiur Rahman Rafit (rafiurrahmanrafit.com) for DotBD Solutions Limited (www.dotbdsolutions.com)',
      })
    );
  }
}
