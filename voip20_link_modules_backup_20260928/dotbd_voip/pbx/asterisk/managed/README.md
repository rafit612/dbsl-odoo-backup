# Asterisk managed by Odoo

With **Odoo Configures the PBX** ticked on a PBX provider, Odoo holds the
carrier line (SIP server, username, password, caller ID, codecs), who rings
for incoming calls, and every user's extension. Asterisk keeps no settings of
its own: it loads them from Odoo each time it starts or reloads.

Setup, once:

1. Copy these files to `/etc/asterisk/` (or your Asterisk config folder, and
   fix the `#exec` paths in `pjsip.conf` and `extensions.conf`).
2. In `asterisk.conf`, under `[options]`, add `execincludes = yes`.
3. In Odoo, open the provider, tick **Odoo Configures the PBX**, fill the
   **Carrier Line** tab, and copy the **Configuration Link** from the
   **Asterisk Link** tab into `odoo-link.conf` (one line). Keep that file
   readable only by Asterisk: the link carries the configuration token.
4. Pick a manager password, put it in `manager.conf` and in the provider's
   **Manager Password**, then restart Asterisk.
5. Press **Apply to Asterisk**, then **Check Status**.

After that, every change is made in Odoo and sent with **Apply to Asterisk**.
