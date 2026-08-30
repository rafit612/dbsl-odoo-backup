# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
"""Review-before-write wizard for Hikvision HTTP Listening (event push).

Pressing "Configure Push on Device" used to fire a PUT straight at the device.
That is fine when Odoo and the device sit on the same LAN, and useless
otherwise: on Odoo.sh — or any setup where the device is behind NAT — Odoo
cannot open a connection to the device at all, so the button could only ever
fail. Yet the settings it *would* have written are exactly what the customer
needs in order to type them into the device panel by hand.

So the button now opens this wizard, which

* shows every value that will be sent, all of it editable;
* renders the exact XML payload;
* renders ready-to-run ``curl`` one-liners for Linux/macOS and for the Windows
  Command Prompt;
* renders the settings block to paste into ``tools/configure_push.sh`` or
  ``tools/configure_push.bat``;
* spells out the click-path for doing it on the device's own web page;

and only writes to the device if the user presses the button.
"""
import datetime

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

PASSWORD_PLACEHOLDER = 'YOUR_DEVICE_PASSWORD'
ISAPI_PATH = '/ISAPI/Event/notification/httpHosts/1'
ISAPI_TIME_PATH = '/ISAPI/System/time'


class HikvisionPushConfigWizard(models.TransientModel):
    _name = 'hikvision.push.config.wizard'
    _description = 'Review Hikvision Event Push Settings'

    device_id = fields.Many2one(
        'biometric.device.details', string='Device',
        required=True, ondelete='cascade', readonly=True,
        domain=[('vendor', '=', 'hikvision')])

    @api.constrains('device_id')
    def _check_hikvision_vendor(self):
        """ISAPI HTTP Host Notification is a Hikvision-only mechanism.

        ZKTeco devices push over ADMS (/iclock/*) instead and are configured
        from their own device form, so this wizard must never be pointed at
        one. The domain above is a UI hint only — Odoo does not enforce a
        Many2one domain on create()/write() — so this constraint is what
        actually holds the line (same finding as Phase 4's transfer wizards).
        """
        for wizard in self:
            if wizard.device_id.vendor != 'hikvision':
                raise ValidationError(_(
                    'Event push configuration is a Hikvision (ISAPI) feature. '
                    '%s is a ZKTeco device — configure its ADMS push settings '
                    'on the device form instead.'
                ) % wizard.device_id.name)

    # ── What the device will be told to call ──────────────────────────────
    protocol = fields.Selection([
        ('http', 'HTTP'),
        ('https', 'HTTPS'),
    ], string='Protocol', required=True, default='http',
        help='HTTPS only works if Odoo is actually served over HTTPS on the '
             'port below and the device firmware supports it. Terminals reject '
             'HTTPS to a bare IP address — use a domain name.')
    host = fields.Char(
        string='Odoo Host', required=True,
        help='IP address or domain name of THIS Odoo server, as the device '
             'sees it. Not localhost — the device dials out, so it must be an '
             'address reachable from the device network.')
    port = fields.Integer(
        string='Odoo Port', required=True, default=80,
        help='Port Odoo answers on from the device network. 8069 for a plain '
             'local install, 80 or 443 behind a reverse proxy.')
    path = fields.Char(
        string='Listening Path', required=True,
        help='URL path on Odoo that receives the events. It ends with the '
             'database name — change the database and this must change too. '
             'The device caps this at 128 characters.')

    # ── Read-only context, so the manual route is self-contained ──────────
    device_ip = fields.Char(related='device_id.device_ip', readonly=True)
    device_port = fields.Integer(related='device_id.port_number', readonly=True)
    device_use_https = fields.Boolean(
        related='device_id.use_https', readonly=True, string='Device Uses HTTPS',
        help='Whether the device\'s own web page is https://. Decides the '
             'scheme in every command generated here, and whether they carry '
             'curl\'s -k to skip the self-signed certificate check.')
    device_username = fields.Char(
        related='device_id.device_username', readonly=True)
    include_password = fields.Boolean(
        string='Put the password in the commands', default=False,
        help='Off by default: the commands below are meant to be copied into '
             'chats and tickets, and the device password should not travel '
             'that way. Turn it on only when you are pasting straight into '
             'your own terminal.')

    addressing_format = fields.Char(
        string='Addressing Format', compute='_compute_preview', readonly=True,
        help='Which XML element the device expects the address in. Derived '
             'from the host: a literal IP goes in <ipAddress>, a domain name '
             'goes in <hostName>. Sending the wrong one is rejected with '
             '"badXmlContent".')
    endpoint_preview = fields.Char(
        string='Full Listening URL', compute='_compute_preview', readonly=True)
    warning_text = fields.Text(
        string='Warnings', compute='_compute_preview', readonly=True)

    xml_body = fields.Text(
        string='ISAPI Payload', compute='_compute_preview', readonly=True)
    curl_unix = fields.Text(
        string='Linux / macOS Terminal', compute='_compute_preview',
        readonly=True)
    curl_windows = fields.Text(
        string='Windows Command Prompt', compute='_compute_preview',
        readonly=True)
    script_settings = fields.Text(
        string='Answers for the Script', compute='_compute_preview',
        readonly=True,
        help='What to type when the setup script asks. The scripts prompt for '
             'these at run time — there is nothing to edit inside them.')
    manual_steps = fields.Text(
        string='On the Device Web Page', compute='_compute_preview',
        readonly=True)
    steps_windows = fields.Text(
        string='Windows — step by step', compute='_compute_preview',
        readonly=True)
    steps_linux = fields.Text(
        string='Linux — step by step', compute='_compute_preview',
        readonly=True)
    steps_macos = fields.Text(
        string='macOS — step by step', compute='_compute_preview',
        readonly=True)

    # ── Device clock ──────────────────────────────────────────────────────
    # A push-only device is never contacted by Odoo, so "Test Connection" —
    # which is what normally detects the clock and timezone — can never run.
    # Nothing else fills these in, and a wrong offset shifts every punch that
    # arrives without one by a fixed number of hours. So the wizard is where
    # they get set, by hand, from what the device's own web page reports.
    device_tz_offset = fields.Float(
        related='device_id.device_tz_offset', readonly=False,
        string='Device UTC Offset (Hours)')
    device_tz_raw = fields.Char(
        related='device_id.device_tz_raw', readonly=True,
        string='Detected Timezone String')
    device_tz_checked = fields.Datetime(
        related='device_id.device_tz_checked', readonly=True,
        string='Clock Last Checked')
    odoo_utc_offset = fields.Float(
        string='Odoo Interprets Punches As (UTC±)',
        compute='_compute_preview', readonly=True)
    clock_steps = fields.Text(
        string='Device Clock', compute='_compute_preview', readonly=True)
    curl_read_time = fields.Text(
        string='Read the device clock', compute='_compute_preview',
        readonly=True)

    # ─────────────────────────────────────────────────────────────────────
    # PREVIEW
    # ─────────────────────────────────────────────────────────────────────
    def _password_for_display(self):
        """The device password, or a placeholder.

        ``device_password`` is gated behind the manager group, so a plain user
        reading it gets False rather than an error — the placeholder covers
        both that and the deliberate opt-out.
        """
        self.ensure_one()
        if not self.include_password:
            return PASSWORD_PLACEHOLDER
        return self.device_id.device_password or PASSWORD_PLACEHOLDER

    def _collect_warnings(self):
        """Everything that will bite before the user finds out the hard way."""
        self.ensure_one()
        host = (self.host or '').strip()
        problems = []
        if not host:
            problems.append(_(
                '• No host set. The device has nothing to call.'))
        elif host in ('localhost', '127.0.0.1', '::1'):
            problems.append(_(
                '• "%s" means "myself" to whoever asks, so the device would '
                'call its own web server. Use the LAN IP or public domain of '
                'this Odoo server.') % host)
        addressing = self.device_id.push_addressing_for(host)[0] \
            if host else 'hostname'
        if self.protocol == 'https' and addressing == 'ipaddress':
            problems.append(_(
                '• HTTPS to a bare IP address is refused by the terminal '
                'firmware — the certificate can never match. Use a domain '
                'name, or switch to HTTP.'))
        if self.path and not self.path.startswith('/'):
            problems.append(_('• The listening path must start with "/".'))
        if self.path and len(self.path) > 128:
            problems.append(_(
                '• The listening path is %s characters; the device stores at '
                'most 128 and will truncate or reject it.') % len(self.path))
        if not self.device_id.device_ip:
            problems.append(_(
                '• This device record has no IP address, so Odoo cannot write '
                'the settings itself. Use the command or the device web page '
                'below.'))
        if not self.device_id.mac_address:
            problems.append(_(
                '• No MAC address on this device record. Pushed events are '
                'matched back to the device by MAC first — fill it in on the '
                'device form (Network → Wired/Wi-Fi on the device panel) or '
                'punches may arrive unattributed.'))
        if not self.device_id.device_tz_checked:
            gap = round((self.device_tz_offset or 0.0)
                        - self._odoo_utc_offset(), 2)
            problems.append(_(
                '• The device clock has never been read, because Odoo has '
                'never contacted this device. Set "Device UTC Offset" on the '
                'Device clock tab to match what the device panel shows, or '
                'punches that arrive without an offset will be stored %+g '
                'hours out.') % gap if gap else _(
                '• The device clock has never been read, because Odoo has '
                'never contacted this device. Confirm the offset on the '
                'Device clock tab matches what the device panel shows.'))
        return '\n'.join(problems)

    def _odoo_utc_offset(self):
        """Hours east of UTC that Odoo will use to interpret this device."""
        self.ensure_one()
        try:
            zone = pytz.timezone(self.device_id._get_device_timezone())
        except Exception:  # noqa: BLE001 - unknown or missing tz name
            return 0.0
        now = datetime.datetime.now(pytz.utc).replace(tzinfo=None)
        return zone.utcoffset(now).total_seconds() / 3600.0

    @api.depends('host', 'port', 'path', 'protocol', 'include_password',
                 'device_id', 'device_tz_offset')
    def _compute_preview(self):
        for wiz in self:
            host = (wiz.host or '').strip()
            port = wiz.port or 0
            path = (wiz.path or '').strip()
            device = wiz.device_id

            addressing, tag = device.push_addressing_for(host)
            wiz.addressing_format = '%s  (<%s>)' % (addressing, tag)
            wiz.endpoint_preview = '%s://%s:%s%s' % (
                wiz.protocol or 'http', host or '?', port or '?', path or '')
            wiz.warning_text = wiz._collect_warnings()

            body = device.push_xml_body(host, port, wiz.protocol, path)
            wiz.xml_body = body

            target = 'http%s://%s:%s%s' % (
                's' if device.use_https else '',
                device.device_ip or 'DEVICE_IP',
                device.port_number or 80,
                ISAPI_PATH)
            credentials = '%s:%s' % (
                device.device_username or 'admin', wiz._password_for_display())

            # -k on HTTPS devices. Terminals ship a self-signed certificate
            # named "tmp_comm.cert", which can never match an IP address, so
            # without it curl refuses with "certificate subject name ... does
            # not match target hostname" and the command looks broken. Odoo's
            # own ISAPI client already connects with verify=False for exactly
            # this reason.
            tls = ' -k' if device.use_https else ''
            # -sS drops curl's progress meter but keeps errors. Without it
            # the XML reply arrives buried in a block of transfer counters,
            # which is what the person following these steps has to read.
            quiet = ' -sS'

            # Single quotes are safe: the payload contains double quotes only.
            wiz.curl_unix = (
                "curl --digest%(tls)s%(quiet)s -u '%(cred)s' \\\n"
                "     -X PUT '%(target)s' \\\n"
                "     -H 'Content-Type: application/xml' \\\n"
                "     --data-binary '%(body)s'"
            ) % {'cred': credentials, 'target': target, 'body': body,
                 'tls': tls, 'quiet': quiet}

            # cmd.exe: quoting protects < and >, and curl's C runtime turns
            # \" back into a literal quote, so the payload survives intact.
            wiz.curl_windows = (
                'curl.exe --digest%(tls)s%(quiet)s -u "%(cred)s" -X PUT "%(target)s" '
                '-H "Content-Type: application/xml" --data-binary "%(body)s"'
            ) % {'cred': credentials, 'target': target, 'tls': tls,
                 'quiet': quiet,
                 'body': body.replace('"', '\\"')}

            # Three read-only follow-up calls, handed over as commands so the
            # person at the keyboard can finish the job without coming back
            # into Odoo: confirm what was written, and fetch the two values a
            # Push-only device cannot give Odoo any other way (MAC address and
            # clock offset).
            base_url = target.replace(ISAPI_PATH, '')

            def _curl(path, windows=False):
                if windows:
                    return 'curl.exe --digest%s%s -u "%s" "%s%s"' % (
                        tls, quiet, credentials, base_url, path)
                return "curl --digest%s%s -u '%s' '%s%s'" % (
                    tls, quiet, credentials, base_url, path)

            readback = _curl(ISAPI_PATH.rsplit('/', 1)[0])
            readback_win = _curl(ISAPI_PATH.rsplit('/', 1)[0], windows=True)
            read_mac = _curl('/ISAPI/System/deviceInfo')
            read_mac_win = _curl('/ISAPI/System/deviceInfo', windows=True)
            read_time = _curl(ISAPI_TIME_PATH)
            read_time_win = _curl(ISAPI_TIME_PATH, windows=True)
            device_host = device.device_ip or 'DEVICE_IP'
            success = '<statusString>OK</statusString>'

            conn_note = _(
                'These commands talk to the device at %(scheme)s://%(dip)s:%(dport)s\n'
                '%(tlsnote)s'
                '\n'
                'If that is wrong, fix it on the device form before copying\n'
                'anything: "Port Number" and the "Use HTTPS" tick decide what\n'
                'gets generated here.\n'
                '  Port 80  goes with HTTPS off  (the factory default)\n'
                '  Port 443 goes with HTTPS on\n'
                'Those are only conventions — if your device answers HTTPS on\n'
                '8443, put 8443 in the port and tick HTTPS. What must match is\n'
                'the tick and what the device web page actually speaks, not the\n'
                'port number.\n'
            ) % {
                'scheme': 'https' if device.use_https else 'http',
                'dip': device_host,
                'dport': device.port_number or (443 if device.use_https else 80),
                'tlsnote': _(
                    'The -k is deliberate. These terminals ship a self-signed\n'
                    'certificate named "tmp_comm.cert" that can never match an\n'
                    'IP address, so without -k curl stops with "certificate\n'
                    'subject name does not match target hostname".\n'
                ) if device.use_https else _(
                    'Plain HTTP, so no certificate is involved.\n'),
            }

            wiz.steps_windows = _(
                'Do this on a Windows PC that is on the same network or Wi-Fi '
                'as the device.\n'
                '\n'
                '%(conn)s'
                '\n'
                '1. Open the Command Prompt.\n'
                '   Press the Windows key, type   cmd   and press Enter.\n'
                '\n'
                '2. Check that curl is available. Type:\n'
                '       curl --version\n'
                '   You should see a line starting with "curl 8..." (any\n'
                '   version is fine). If Windows says\n'
                '   \'curl\' is not recognized, this PC is older than the\n'
                '   Windows 10 April 2018 update — update Windows, or use\n'
                '   tools/configure_push.py instead.\n'
                '\n'
                '3. Check that this PC can see the device. Type:\n'
                '       ping %(dip)s\n'
                '   You want "Reply from %(dip)s". "Request timed out" or\n'
                '   "Destination host unreachable" means this PC is on a\n'
                '   different network from the device, or the IP is wrong —\n'
                '   fix that before going on, nothing else will work.\n'
                '\n'
                '4. Copy the command from the box below and paste it into the\n'
                '   Command Prompt. Right-click pastes; Ctrl+V may not.\n'
                '   Press Enter.\n'
                '\n'
                '5. It worked if the reply contains:\n'
                '       %(ok)s\n'
                '\n'
                '6. To read back what the device now holds, without changing\n'
                '   anything:\n'
                '       %(readback)s\n'
                '\n'
                '7. Get the MAC ADDRESS. Odoo matches an incoming punch to a\n'
                '   device by MAC first, and on a Push-only device it can never\n'
                '   read it itself, so it has to be typed in:\n'
                '       %(readmac)s\n'
                '   Copy what is between <macAddress> and </macAddress> into\n'
                '   the "MAC Address" field on the device form in Odoo.\n'
                '\n'
                '8. Get the CLOCK OFFSET. Punches that arrive without an offset\n'
                '   of their own are interpreted using it, so a wrong value\n'
                '   puts them on the wrong hour:\n'
                '       %(readtime)s\n'
                '   Take the offset off the end of <localTime> — in\n'
                '   2026-07-28T00:55:39+08:00 that is +08:00, so type 8 into\n'
                '   "Device UTC Offset (Hours)". +05:30 would be 5.5, -05:00\n'
                '   would be -5. Ignore the sign in <timeZone>: Hikvision\n'
                '   inverts it, so "CST-8:00:00" is also +8.\n'
                '\n'
                '   Steps 7 and 8 are exactly what the bundled setup scripts\n'
                '   print for you — tools/configure_push%(ext)s --time\n'
                '\n'
                'If it fails:\n'
                '  • 401 / "Unauthorized"   → wrong device username or\n'
                '    password. Hikvision locks the account for a few minutes\n'
                '    after several wrong tries; wait 5 minutes.\n'
                '  • "Failed to connect"    → step 3 is the problem.\n'
                '  • "badXmlContent"        → the Odoo Host and the Addressing\n'
                '    Format above disagree. Re-copy the command from this\n'
                '    page after correcting the fields.\n'
            ) % {'dip': device_host, 'ok': success, 'readback': readback_win,
                 'readmac': read_mac_win, 'readtime': read_time_win,
                 'ext': '.bat', 'conn': conn_note}

            wiz.steps_linux = _(
                'Do this on a Linux computer that is on the same network or '
                'Wi-Fi as the device.\n'
                '\n'
                '%(conn)s'
                '\n'
                '1. Open a terminal.\n'
                '   Debian / Ubuntu / Mint . . Ctrl+Alt+T\n'
                '   Fedora (GNOME) . . . . . . press Super, type Terminal\n'
                '   Arch / Manjaro . . . . . . whichever terminal your desktop\n'
                '                              ships (Konsole, Alacritty, …)\n'
                '\n'
                '2. Check that curl is installed. Type:\n'
                '       curl --version\n'
                '   If it says "command not found", install it:\n'
                '       Debian / Ubuntu / Mint   sudo apt update && sudo apt install curl\n'
                '       Fedora / RHEL / Rocky    sudo dnf install curl\n'
                '       Arch / Manjaro           sudo pacman -S curl\n'
                '       openSUSE                 sudo zypper install curl\n'
                '       Alpine                   sudo apk add curl\n'
                '\n'
                '3. Check that this computer can see the device. Type:\n'
                '       ping -c 3 %(dip)s\n'
                '   You want "64 bytes from %(dip)s". "Destination Host\n'
                '   Unreachable" or 100%% packet loss means this computer is\n'
                '   on a different network from the device, or the IP is\n'
                '   wrong — fix that first, nothing else will work.\n'
                '\n'
                '4. Copy the command from the box below and paste it into the\n'
                '   terminal. In a terminal, paste is Ctrl+Shift+V — plain\n'
                '   Ctrl+V does nothing. Press Enter.\n'
                '\n'
                '5. It worked if the reply contains:\n'
                '       %(ok)s\n'
                '\n'
                '6. To read back what the device now holds, without changing\n'
                '   anything:\n'
                '       %(readback)s\n'
                '\n'
                '7. Get the MAC ADDRESS. Odoo matches an incoming punch to a\n'
                '   device by MAC first, and on a Push-only device it can never\n'
                '   read it itself, so it has to be typed in:\n'
                '       %(readmac)s\n'
                '   Copy what is between <macAddress> and </macAddress> into\n'
                '   the "MAC Address" field on the device form in Odoo.\n'
                '\n'
                '8. Get the CLOCK OFFSET. Punches that arrive without an offset\n'
                '   of their own are interpreted using it, so a wrong value\n'
                '   puts them on the wrong hour:\n'
                '       %(readtime)s\n'
                '   Take the offset off the end of <localTime> — in\n'
                '   2026-07-28T00:55:39+08:00 that is +08:00, so type 8 into\n'
                '   "Device UTC Offset (Hours)". +05:30 would be 5.5, -05:00\n'
                '   would be -5. Ignore the sign in <timeZone>: Hikvision\n'
                '   inverts it, so "CST-8:00:00" is also +8.\n'
                '\n'
                '   Steps 7 and 8 are exactly what the bundled setup scripts\n'
                '   print for you — tools/configure_push%(ext)s --time\n'
                '\n'
                'If it fails:\n'
                '  • 401 / "Unauthorized"   → wrong device username or\n'
                '    password. Hikvision locks the account for a few minutes\n'
                '    after several wrong tries; wait 5 minutes.\n'
                '  • "Failed to connect"    → step 3 is the problem.\n'
                '  • "badXmlContent"        → the Odoo Host and the Addressing\n'
                '    Format above disagree. Re-copy the command from this\n'
                '    page after correcting the fields.\n'
            ) % {'dip': device_host, 'ok': success, 'readback': readback,
                 'readmac': read_mac, 'readtime': read_time,
                 'ext': '.sh', 'conn': conn_note}

            wiz.steps_macos = _(
                'Do this on a Mac that is on the same network or Wi-Fi as the '
                'device.\n'
                '\n'
                '%(conn)s'
                '\n'
                '1. Open Terminal.\n'
                '   Press Cmd+Space, type   Terminal   and press Enter.\n'
                '\n'
                '2. curl is already installed on every Mac — nothing to do.\n'
                '\n'
                '3. Check that this Mac can see the device. Type:\n'
                '       ping -c 3 %(dip)s\n'
                '   You want "64 bytes from %(dip)s".\n'
                '\n'
                '4. Copy the Linux / macOS command from the box below, paste\n'
                '   it with Cmd+V and press Enter.\n'
                '\n'
                '5. It worked if the reply contains:\n'
                '       %(ok)s\n'
                '\n'
                '6. To read back what the device now holds:\n'
                '       %(readback)s\n'
                '\n'
                '7. Get the MAC ADDRESS. Odoo matches an incoming punch to a\n'
                '   device by MAC first, and on a Push-only device it can never\n'
                '   read it itself, so it has to be typed in:\n'
                '       %(readmac)s\n'
                '   Copy what is between <macAddress> and </macAddress> into\n'
                '   the "MAC Address" field on the device form in Odoo.\n'
                '\n'
                '8. Get the CLOCK OFFSET. Punches that arrive without an offset\n'
                '   of their own are interpreted using it, so a wrong value\n'
                '   puts them on the wrong hour:\n'
                '       %(readtime)s\n'
                '   Take the offset off the end of <localTime> — in\n'
                '   2026-07-28T00:55:39+08:00 that is +08:00, so type 8 into\n'
                '   "Device UTC Offset (Hours)". +05:30 would be 5.5, -05:00\n'
                '   would be -5. Ignore the sign in <timeZone>: Hikvision\n'
                '   inverts it, so "CST-8:00:00" is also +8.\n'
                '\n'
                '   Steps 7 and 8 are exactly what the bundled setup scripts\n'
                '   print for you — tools/configure_push%(ext)s --time\n'
            ) % {'dip': device_host, 'ok': success, 'readback': readback,
                 'readmac': read_mac, 'readtime': read_time,
                 'ext': '.sh', 'conn': conn_note}

            odoo_offset = wiz._odoo_utc_offset()
            wiz.odoo_utc_offset = odoo_offset
            device_offset = wiz.device_tz_offset or 0.0
            gap = round(device_offset - odoo_offset, 2)

            wiz.curl_read_time = read_time

            wiz.clock_steps = _(
                'Why this matters\n'
                '----------------\n'
                'Most punches arrive stamped with their own offset, like\n'
                '  2026-07-28T00:55:39+08:00\n'
                'and those are trusted exactly as sent — nothing to do.\n'
                '\n'
                'But some firmware sends a bare timestamp with no offset. For\n'
                'those, Odoo falls back to the "Device UTC Offset" below. In a\n'
                'Push-only setup Odoo never contacts the device, so nothing\n'
                'can detect that value — if it is wrong, or left at 0, every\n'
                'such punch lands at the wrong hour.\n'
                '\n'
                'What to do\n'
                '----------\n'
                '1. Open http%(s)s://%(dip)s in a browser, sign in as '
                '%(duser)s, and go to\n'
                '     System → System Settings → Time Settings\n'
                '\n'
                '2. Read the Time Zone shown there and type it into "Device '
                'UTC Offset"\n'
                '   below as a number of hours:\n'
                '     GMT+06:00  ->  6        GMT-05:00  ->  -5\n'
                '     GMT+05:30  ->  5.5      GMT+00:00  ->  0\n'
                '   Hikvision writes the same setting internally with the sign\n'
                '   inverted ("CST-8:00:00" means GMT+08:00, so you type 8).\n'
                '   Reading it over the network instead:\n'
                '     %(readtime)s\n'
                '   and take the offset off the end of <localTime>.\n'
                '\n'
                '3. While you are on that page, check the clock itself is\n'
                '   right. A timezone setting cannot fix a device whose actual\n'
                '   time is wrong — set it there, or tick "NTP" and point it at\n'
                '   a time server the device can reach.\n'
                '\n'
                'Current state\n'
                '-------------\n'
                '  Device offset (this form)  UTC%(dev)+g\n'
                '  Odoo interprets punches as UTC%(odoo)+g\n'
                '  Difference                 %(gap)+g hours%(verdict)s\n'
                '\n'
                'If those two disagree, either correct the offset below to '
                'match\n'
                'the device, or change Time Sync Method / Custom Timezone on '
                'the\n'
                'device form so Odoo reads punches the device\'s way.'
            ) % {
                's': 's' if device.use_https else '',
                'dip': device.device_ip or 'the device IP',
                'duser': device.device_username or 'admin',
                'readtime': wiz.curl_read_time.replace('\n', ' '),
                'dev': device_offset,
                'odoo': odoo_offset,
                'gap': gap,
                'verdict': _('  — every offset-less punch lands here')
                           if gap else _('  — agreed'),
            }

            wiz.script_settings = (
                'Device IP address . . . . . . %(dip)s\n'
                'Device web port . . . . . . . %(dport)s\n'
                'Device web page is https? . . %(dhttps)s\n'
                'Device username . . . . . . . %(duser)s\n'
                'Device password . . . . . . . %(dpass)s\n'
                'Odoo listening endpoint . . . %(endpoint)s\n'
                '\n'
                'The script works the rest out from that last line:\n'
                '  protocol %(proto)s · host %(host)s · port %(port)s\n'
                '  path %(path)s\n'
                '  address type %(addr)s (it decides this itself)'
            ) % {
                'dip': device.device_ip or '',
                'dport': device.port_number or (443 if device.use_https else 80),
                'dhttps': 'yes' if device.use_https else 'no',
                'duser': device.device_username or 'admin',
                'dpass': wiz._password_for_display(),
                'proto': (wiz.protocol or 'http').upper(),
                'host': host,
                'port': port,
                'path': path,
                'addr': addressing,
                'endpoint': wiz.endpoint_preview,
            }

            wiz.manual_steps = _(
                'Open http%(s)s://%(dip)s in a browser and sign in as '
                '%(duser)s, then go to\n'
                '  Configuration → Network → Advanced → HTTP Listening\n'
                '(older firmware: Network → Advanced Settings → HTTP '
                'Listening)\n'
                'and set the first entry to:\n\n'
                '  Protocol Type . . . . %(proto)s\n'
                '  Server Address  . . . %(host)s\n'
                '  Port  . . . . . . . . %(port)s\n'
                '  URL . . . . . . . . . %(path)s\n\n'
                'Leave authentication as None, save, then punch once on the '
                'device. "Last Pushed Event" on the device form should update '
                'within a few seconds.'
            ) % {
                's': 's' if device.use_https else '',
                'dip': device.device_ip or 'the device IP',
                'duser': device.device_username or 'admin',
                'proto': (wiz.protocol or 'http').upper(),
                'host': host or '?',
                'port': port or '?',
                'path': path or '?',
            }

    # ─────────────────────────────────────────────────────────────────────
    # ACTIONS
    # ─────────────────────────────────────────────────────────────────────
    def action_apply(self):
        """Write the reviewed settings into the device over ISAPI."""
        self.ensure_one()
        url = self.device_id.apply_push_config(
            self.host, self.port, self.protocol, self.path)
        # Keep the manually corrected address, so the next visit and the
        # "Listening Endpoint" field agree with what the device was told.
        base = '%s://%s:%s' % (self.protocol, self.host, self.port)
        if self.device_id.push_server_url != base:
            self.device_id.push_server_url = base
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Push configured'),
                'message': _(
                    'The device will now send events to %(url)s.\n'
                    'Punch once to confirm — "Last Pushed Event" should update '
                    'within a few seconds.'
                ) % {'url': url},
                'type': 'success',
                'sticky': True,
                'next': {'type': 'ir.actions.act_window_close'},
            }
        }

    def action_check(self):
        """Read back what the device currently holds, without changing it."""
        self.ensure_one()
        return self.device_id.action_check_push_config()

    def action_reset_defaults(self):
        """Throw away edits and re-derive from the configured Odoo URL."""
        self.ensure_one()
        defaults = self.device_id.push_config_defaults()
        if not defaults.get('host'):
            raise UserError(_(
                'Nothing to reset to — neither "Odoo URL for the Device" on '
                'the device form nor the system Web Base URL is set.'))
        self.write(defaults)
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }
