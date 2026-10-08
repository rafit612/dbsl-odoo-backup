# Dot BD VoIP Middleware 1.3.11

The Odoo PBX provider form can trigger an immediate tenant sync after pairing.
The middleware stores only a SHA-256 hash of the provider-scoped sync credential;
the credential is sent over HTTPS and is not shown in the Odoo form. Existing
tenants can be paired again with a fresh one-time token; the matching protected
Odoo configuration link reuses the existing tenant instead of allocating a
duplicate PBX instance.

Self-hosted control panel and tenant-isolated Asterisk runner for the
`dotbd_voip` Odoo addon. Install this package on the Bangladesh PBX host; Odoo
can remain on a separate server. Odoo remains the source of business settings.

The middleware runs one Asterisk service and configuration/audio cache per
company. Pairing sends a protected Odoo configuration link over HTTPS. Each
tenant gets isolated SIP, AMI, WSS, RTP and AI ports, database rows, files and
logs. The middleware does not proxy live call audio. Cached WAV prompts remain
available while Odoo is temporarily unreachable.

## Security and network monitor

After signing in, open **Security monitor** to review source IP activity,
administrator and API requests, failed sign-ins, common scanner probes,
crawler-like traffic, HTTP errors, per-company request trails, and hourly
trends. The page retains request metadata for 30 days and deliberately does
not store request bodies, query strings, cookies, passwords, API tokens, or
call audio. Scanner and crawler labels use request paths and user-agent
heuristics; they are signals for review, not proof of malicious activity.

Administrators can block or unblock a public IP at the middleware's HTTP
portal/API layer. Each Gunicorn worker refreshes its block list within two
seconds. This action does not change SIP, AMI, RTP, host firewall, or
Cloudflare rules. Repeated sign-in failures and scanner signals can trigger a
throttled email alert when SMTP delivery is configured. The Overview page
also charts host RX/TX rates from Linux network counters while the dashboard
is open, alongside resource and per-company usage charts. These host rates
exclude loopback traffic and are not per-customer packet captures.

When the public portal is behind Cloudflare or another reverse proxy,
configure Nginx's trusted real-IP module for that proxy and overwrite
`X-Real-IP` before enabling IP-based blocking. The middleware trusts that
header only when the direct peer is loopback (the local Nginx-to-Gunicorn
connection); it never accepts a visitor-supplied forwarding header directly.

## Multiple PBXs and non-Odoo gateways

Create a separate one-time Odoo pairing for each PBX/provider instance and
give each pairing the same **Organization** label. Every instance receives
its own SIP/AMI/WSS/RTP ports, service, configuration files and Odoo sync
credential; the overview groups the instances under that organization. An
instance allocation limit of 50 currently applies.

For non-Odoo software, use **Gateway companies** to register the company,
allow multiple source IPs/CIDRs, set a per-minute request ceiling, and issue
a one-time bearer token. The metadata endpoint is
`POST /api/v1/gateway/<slug>/activity`. It accepts only small JSON metadata
such as event type, direction, status and byte counts. The connector token is
stored as a hash; a newly issued token is encrypted only until it is shown
once. Request bodies are never persisted or cached. Only IP, route template,
event type, result code, byte counts and timestamps are logged for 30 days.
Unapproved IPs and rate-limit events trigger a throttled email warning when
SMTP is configured. Admins can block/unblock the connector or use the
Security monitor's HTTP IP block. This metadata API is not an arbitrary
reverse proxy or a SIP media relay; forwarding customer-specific business
traffic requires a separately configured protocol/upstream.

## Local test mode

`install-local.sh` runs a development portal at `http://127.0.0.1:8787`, uses
the existing local PostgreSQL instance and assigns an alternate port range, so
the machine's existing Asterisk can remain running. It is for local testing,
not Internet deployment. The local data and secrets are stored under `.local/`
and are deliberately excluded from release archives.

## Server installation

1. Point a DNS name (for example `pbx.example.com`) at the Bangladesh server
   and allow TCP 80 for Let's Encrypt issuance/renewal.
2. Extract this package on a dedicated Debian/Ubuntu host. The installer does
   not change cloud/host firewall rules, and refuses to proceed if system
   Asterisk or Nginx is already running.
3. Run `sudo ./install.sh --domain pbx.example.com --email admin@example.com`.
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

Network ports: TCP 443 for portal and WSS (per-tenant WSS ports 8089–8138),
UDP SIP 5070–5119 and RTP 10000–59999. Restrict each AMI port (5038–5087) to
the corresponding Odoo server IP. Configure the cloud firewall separately.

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
