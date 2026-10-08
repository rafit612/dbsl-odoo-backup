# Dot BD VoIP Middleware 1.3.0

Self-hosted control panel and tenant-isolated Asterisk runner for the
`dotbd_voip` Odoo addon. Install this package on the Bangladesh PBX host; Odoo
can remain on a separate server. Odoo remains the source of business settings.

The middleware runs one Asterisk service and configuration/audio cache per
company. Pairing sends a protected Odoo configuration link over HTTPS. Each
tenant gets isolated SIP, AMI, WSS, RTP and AI ports, database rows, files and
logs. The middleware does not proxy live call audio. Cached WAV prompts remain
available while Odoo is temporarily unreachable.

## Local test mode

`install-local.sh` runs a development portal at `http://127.0.0.1:8787`, uses
the existing local PostgreSQL instance and assigns an alternate port range, so
the machine's existing Asterisk can remain running. It is for local testing,
not Internet deployment. The local data and secrets are stored under `.local/`
and are deliberately excluded from release archives.

## Server installation

1. Point the portal name (for example `pbx.example.com`) and a direct,
   DNS-only signaling name (for example `sip.pbx.example.com`) at the server.
   Allow TCP 80 for Let's Encrypt issuance/renewal. Do not proxy the signaling
   name through Cloudflare: its A record must resolve directly to this host.
2. Extract this package on a Debian/Ubuntu host. Existing Nginx sites are
   preserved; the installer adds a separate portal site. It refuses to proceed
   if the system Asterisk service is already running.
3. Run `sudo ./install.sh --domain pbx.example.com --signal-host
   sip.pbx.example.com --odoo-ip 203.0.113.10 --email admin@example.com`.
   It installs Asterisk, PostgreSQL, ffmpeg, Nginx and the middleware service,
   prompts for the portal admin password, and enables HTTPS.
4. Sign in, create a one-time pairing token using the exact Odoo company name,
   then enter the URL and token under the PBX provider's **Middleware Pairing**
   tab in Odoo and press **Connect Middleware**. Choose that company's refresh
   interval in Odoo (1–1440 minutes). The service checks due tenants every
   minute and fetches only when their configured interval has elapsed.
5. The Odoo provider receives its WSS/SIP/AMI settings automatically. Use
   **Sync now**, **Restart PBX**, or **Suspend/Activate** in the portal for
   operations.

Network ports: TCP 443 for the portal; direct TCP WSS 8089–8138; UDP SIP
5070–5119 and RTP 10000–59999. The installer opens these in UFW when active,
and restricts AMI TCP ports 5038–5087 to the supplied Odoo server IP. Apply
matching rules in any provider firewall. Cloudflare's ordinary proxy can serve
the portal on HTTPS, but cannot proxy these assigned signaling/media ports.
The port 80 portal vhost proxies requests to the app for Cloudflare Flexible
mode and serves ACME challenges. Flexible encrypts browser-to-Cloudflare
traffic; Cloudflare-to-origin traffic uses HTTP. Keep the signaling hostname
DNS-only.

## Portal email and account recovery

Open **Email & security** and configure the SMTP host, port, STARTTLS or SSL,
sender address and middleware administrator address. Send a test message
before enabling email OTP. The same mail configuration sends login codes,
password reset codes and throttled host/sync warning notifications. Codes are
valid for 10 minutes, limited to five attempts, and stored as hashes. SMTP
credentials and tenant configuration links are encrypted at rest. Keep the host
key at `/etc/dotbd-voip-middleware/secret.key` protected and encrypt backups
that contain it. If email is unavailable, reset the portal password from the
host console with:

```sh
sudo -u dotbd-middleware /bin/sh -c 'set -a; . /etc/dotbd-voip-middleware/service.env; set +a; cd /usr/lib/dotbd-voip-middleware; python3 reset-admin-password.py'
```

## Monitoring and retention

The overview reports CPU count/load, host RAM/disk, per-company local cache
size, CDR row count, active channels, PBX/AI process memory and CPU time, and
systemd network byte counters when available. Local mode labels network
counters unavailable. High host disk and memory usage and Odoo sync failures
send throttled warning emails when SMTP is configured. The audit page shows
the latest 250 pairing, sync, sign-in and tenant administration actions. The
portal can restart a tenant PBX, sync configuration on demand, or
suspend/reactivate a company.

Open **Storage, SIP users & files** on a company row to view its isolated
configuration and data directories, cached audio, storage usage, generated
SIP endpoints, and assigned PBX ports. Passwords and secret-bearing file
contents remain masked. The portal charts host RAM/disk and company cache size
using live samples collected while an authorized dashboard is open. Its
date-range cleanup only deletes selected cached WAV prompts/hold music or
temporary recording spool copies; it cannot delete PBX configuration, database,
logs or Odoo's canonical recordings. Odoo can regenerate prompt-cache files on
the next sync. Host and tenant trends retain up to 24 hours of samples; host
metrics sample every 10 seconds and a company's storage walk is limited to once
per minute to avoid unnecessary disk I/O and request traffic.

Odoo remains authoritative for sales, CRM, AI provider, quotation-policy,
language, recording and SMS settings. The middleware's tenant pages expose the
PBX configuration it actually caches; those business settings and their
secrets are not mirrored into a second admin system.

Call recordings upload to Odoo and Asterisk keeps a temporary spool copy for
up to seven days. Odoo remains the canonical recording store. Removing a
recording in Odoo does not immediately purge a copy already in the PBX spool;
that copy expires under the seven-day cleanup. Full middleware-side backup and
restore and HA/failover are not included in this release.

## Service commands

```sh
sudo systemctl status dotbd-middleware
sudo journalctl -u dotbd-middleware -f
sudo systemctl list-units 'dotbd-asterisk@*.service'
sudo systemctl list-timers dotbd-middleware-sync.timer
```
