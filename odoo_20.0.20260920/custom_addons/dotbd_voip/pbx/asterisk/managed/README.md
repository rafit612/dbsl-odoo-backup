# Asterisk managed by Odoo

With **Odoo Configures the PBX** ticked on a PBX provider, Odoo holds the
carrier line (SIP server, username, password, caller ID, codecs), who rings
for incoming calls, and every user's extension. Asterisk keeps no settings of
its own: it loads them from Odoo each time it starts or reloads.

Setup, once:

1. Copy these files, including `musiconhold.conf`, to `/etc/asterisk/` (or your Asterisk config folder, and
   fix the `#exec` paths in `pjsip.conf` and `extensions.conf`).
2. In `asterisk.conf`, under `[options]`, add `execincludes = yes`.
3. In Odoo, open the provider, tick **Odoo Configures the PBX**, fill the
   **Carrier Line** tab, and copy the **Configuration Link** from the
   **Asterisk Link** tab into `odoo-link.conf` (one line). Keep that file
   readable only by Asterisk: the link carries the configuration token.
4. Pick a manager password, put it in `manager.conf` and in the provider's
   **Manager Password**, then restart Asterisk.
5. Press **Apply to Asterisk**, then **Check Status**.

The managed fetch script also downloads enabled Odoo WAV prompts to Asterisk's
sound directory and the selected waiting-music recording to its `moh` folder.
The `default` Music-on-Hold class in `musiconhold.conf` plays that uploaded
waiting audio. Set **Office Hours** and the wait duration on the provider to
play the configured closed-hours greeting and end busy/closed calls after the
selected wait time. Greeting playback must be enabled in Phone settings.

For **Always** call recording, also make sure `curl` is installed on the
Asterisk host and `/var/spool/asterisk/monitor` exists and is writable by the
Asterisk service account. Enable call recording in Phone settings, set the
provider's recording policy to **Always**, and upload a recording-notice WAV
if callers should hear an announcement. Asterisk records the bridged call and
posts the WAV to Odoo using the provider's recording endpoint; the endpoint
checks the PBX token and, when configured, its allowed source addresses. Odoo attaches
the audio to the matching call when possible, otherwise it creates an Asterisk
call log. This handoff applies to managed Asterisk calls; other PBX providers
continue using the browser softphone's recording controls.

After that, every change is made in Odoo and sent with **Apply to Asterisk**.
