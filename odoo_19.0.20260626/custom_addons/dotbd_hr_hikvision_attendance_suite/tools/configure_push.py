#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 HIKVISION PUSH SETUP TOOL  --  Dot BD Solutions Limited
 For: Hikvision Biometric HR Attendance Suite (Odoo)
===============================================================================

WHAT THIS SCRIPT DOES
---------------------
It tells your Hikvision terminal where to send attendance punches, by writing
the "HTTP Listening" setting on the device for you.

You normally do not need this script. If Odoo can reach the device (same office
network, or over VPN), just press "Configure Push on Device" on the device form
in Odoo and it does the same thing.

You DO need this script when Odoo cannot reach the device -- which is the normal
situation on Odoo.sh and every other cloud hosting. Odoo runs on the internet,
your device sits behind your office router, so Odoo cannot dial in. The device
can still dial OUT to Odoo; it just has to be told the address by hand.

Run this script from any computer on the SAME NETWORK as the device.


WHY NOT JUST TYPE IT ON THE DEVICE SCREEN?
------------------------------------------
Because the setting is not on the device's touchscreen menu. It only exists in
the device's web interface and in its API. This script uses the API.

*** IMPORTANT ***
The screen on the device called "ISUP" is NOT this setting. ISUP is a different,
closed protocol that this module does not use. Its "Register Status" will always
show Offline -- that is expected and harmless. Ignore it completely.


-------------------------------------------------------------------------------
 STEP 1 -- INSTALL PYTHON (skip if you already have it)
-------------------------------------------------------------------------------
This script needs Python 3. Nothing else -- no pip install, no libraries.

  Windows : https://www.python.org/downloads/
            During install, TICK "Add Python to PATH".
  macOS   : already installed, or:  brew install python3
  Linux   : already installed, or:  sudo apt install python3


-------------------------------------------------------------------------------
 STEP 2 -- FILL IN THE SETTINGS BELOW
-------------------------------------------------------------------------------
Edit the six values in the SETTINGS block below, then save the file.
Everything you need is explained there.


-------------------------------------------------------------------------------
 STEP 3 -- RUN IT
-------------------------------------------------------------------------------
Open a terminal / command prompt in the folder containing this file:

  Windows :  python configure_push.py
  macOS   :  python3 configure_push.py
  Linux   :  python3 configure_push.py

Useful options:

  python3 configure_push.py --check
      Read-only. Shows what the device is currently configured with and does
      not change anything. Run this first if you are unsure.

  python3 configure_push.py --test
      Checks that your Odoo address is reachable from this computer, without
      touching the device.


-------------------------------------------------------------------------------
 STEP 4 -- FINISH IN ODOO
-------------------------------------------------------------------------------
The script prints the device's MAC ADDRESS at the end. Copy it into the
"MAC Address" field on the device form in Odoo, and save.

This matters: Odoo identifies an incoming punch by MAC address. If the field is
empty, punches arrive and are thrown away, and "Events Received" stays at 0.

Then punch once on the device. "Last Pushed Event" on the Odoo form should
update within a few seconds.

===============================================================================
"""

# =============================================================================
#  SETTINGS -- EDIT THESE SIX VALUES
# =============================================================================

# -----------------------------------------------------------------------------
# 1) The IP address of your Hikvision device on the local network.
#
#    Find it on the device: Main Menu -> Network -> Wired Network
#    (or Wi-Fi if it is on wireless).
#
#    Example: "192.168.1.201"
# -----------------------------------------------------------------------------
# =============================================================================
#  Nothing below needs editing. The script asks for what it needs when it runs.
#
#  Any answer can also be pre-supplied as an environment variable, and that
#  question is then skipped:
#
#      DEVICE_IP=192.168.1.100 DEVICE_PASSWORD=secret \
#      ODOO_ENDPOINT=https://mycompany.odoo.com/hikvision/event/mydb \
#      python3 configure_push.py
#
#  Recognised: DEVICE_IP DEVICE_PORT DEVICE_HTTPS DEVICE_USERNAME
#              DEVICE_PASSWORD ODOO_ENDPOINT
# =============================================================================

DEVICE_IP = ""
DEVICE_USERNAME = "admin"
DEVICE_PASSWORD = ""
DEVICE_PORT = 80
DEVICE_HTTPS = False
ODOO_ENDPOINT = ""

# =============================================================================

import argparse
import json
import re
import socket
import getpass
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 15
SLOT = 1  # Hikvision devices have 2 notification slots; we use the first.


# ---------------------------------------------------------------- presentation
def head(text):
    print("\n" + "=" * 74)
    print(" " + text)
    print("=" * 74)


def ok(text):
    print("  [ OK ]    " + text)


def info(text):
    print("            " + text)


def warn(text):
    print("  [ NOTE ]  " + text)


def fail(text):
    print("  [ FAIL ]  " + text)


def die(problem, fix):
    print()
    print("-" * 74)
    print(" STOPPED: " + problem)
    print("-" * 74)
    for line in fix.strip().splitlines():
        print(" " + line.strip())
    print()
    sys.exit(1)


# ------------------------------------------------------------------- asking
def ask(question, default="", env=None):
    """One question, with an optional [default]. Enter accepts the default."""
    preset = os.environ.get(env) if env else None
    if preset:
        return preset
    prompt = "  %s [%s]: " % (question, default) if default else "  %s: " % question
    while True:
        try:
            answer = input(prompt).strip()
        except EOFError:
            die("No answer given.", "Run this from a terminal, or set the "
                                    "environment variables listed at the top.")
        answer = answer or default
        if answer:
            return answer
        print("      That one cannot be left empty.")


def ask_secret(question, env=None):
    """Like ask(), but the typing is not echoed."""
    preset = os.environ.get(env) if env else None
    if preset:
        return preset
    while True:
        try:
            answer = getpass.getpass("  %s: " % question)
        except (EOFError, KeyboardInterrupt):
            die("No password given.", "")
        if answer:
            return answer
        print("      The password cannot be empty.")


def ask_yes_no(question, default="no", env=None):
    preset = os.environ.get(env) if env else None
    if preset:
        return preset.strip().lower() in ("1", "y", "yes", "true")
    while True:
        answer = input("  %s (yes/no) [%s]: " % (question, default)).strip().lower()
        answer = answer or default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("      Please answer yes or no.")


def collect_settings(need_odoo):
    """Fill in the module-level settings by asking, unless already supplied."""
    global DEVICE_IP, DEVICE_PORT, DEVICE_HTTPS, DEVICE_USERNAME
    global DEVICE_PASSWORD, ODOO_ENDPOINT

    print("")
    print("  Answer the questions below. Press Enter to accept a [default].")
    print("")
    print("  -- The attendance device -------------------------------")
    print("     The IP is on the device screen under Settings -> Network,")
    print("     and on the device form in Odoo.")
    DEVICE_IP = ask("Device IP address", env="DEVICE_IP")
    DEVICE_PORT = int(ask("Device web port", "80", env="DEVICE_PORT"))
    # 443 almost always means TLS, so default the answer from the port — but
    # still ask, because a device can serve HTTPS on any port.
    DEVICE_HTTPS = ask_yes_no("Is the device's own web page https://",
                              "yes" if DEVICE_PORT == 443 else "no",
                              env="DEVICE_HTTPS")
    DEVICE_USERNAME = ask("Device username", "admin", env="DEVICE_USERNAME")
    print("     This is the device WEB password — not a numeric communication")
    print("     key, and not your Odoo password. It is not shown as you type.")
    DEVICE_PASSWORD = ask_secret("Device password", env="DEVICE_PASSWORD")

    if need_odoo:
        print("")
        print("  -- Your Odoo -------------------------------------------")
        print("     Paste the whole address, exactly as Odoo shows it in the")
        print('     "Listening Endpoint" field on the device form:')
        print("         https://mycompany.odoo.com/hikvision/event/mydatabase")
        print("         http://192.168.1.50:8069/hikvision/event/mydatabase")
        print("     It must be an address the DEVICE can reach — never localhost.")
        ODOO_ENDPOINT = ask("Odoo listening endpoint", env="ODOO_ENDPOINT")


# ------------------------------------------------------------------- transport
def device_scheme():
    """http or https, from the explicit setting rather than from the port."""
    return "https" if DEVICE_HTTPS else "http"


def _opener():
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    base = "%s://%s:%s/" % (device_scheme(), DEVICE_IP, DEVICE_PORT)
    mgr.add_password(None, base, DEVICE_USERNAME, DEVICE_PASSWORD)
    handlers = [urllib.request.HTTPDigestAuthHandler(mgr),
                urllib.request.HTTPBasicAuthHandler(mgr)]
    if DEVICE_HTTPS:
        # The device uses a self-signed certificate; that is normal for a LAN
        # device and does not weaken anything here, because we are talking to a
        # fixed IP on the local network.
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


def device_call(path, method="GET", body=None):
    """One ISAPI request. Returns the response text."""
    url = "%s://%s:%s%s" % (device_scheme(), DEVICE_IP, DEVICE_PORT, path)
    data = body.encode("utf-8") if body else None
    req = urllib.request.Request(url, data=data, method=method)
    if body:
        req.add_header("Content-Type", "application/xml")
    try:
        with _opener().open(req, timeout=TIMEOUT) as resp:
            return resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if exc.code == 401:
            die("The device rejected the username or password.",
                """
                * Check DEVICE_USERNAME and DEVICE_PASSWORD near the top of
                  this file. They are the DEVICE login (the one for its web
                  page), not your Odoo login.
                * Too many wrong attempts locks the account for a few minutes.
                  Wait, then try again.
                """)
        die("The device returned HTTP %s for %s" % (exc.code, path),
            "Device said:\n%s" % detail[:400])
    except urllib.error.URLError as exc:
        die("Could not reach the device at %s:%s" % (DEVICE_IP, DEVICE_PORT),
            """
            * Is DEVICE_IP correct? Check on the device:
              Main Menu -> Network -> Wired Network
            * Is this computer on the SAME network as the device?
              Try:  ping %s
            * Can you open http://%s in a browser from this computer?
            * If the device uses HTTPS, set DEVICE_HTTPS = True above
              (and DEVICE_PORT to whatever port its web page uses,
              usually 443).

            Reported error: %s
            """ % (DEVICE_IP, DEVICE_IP, exc.reason))


def tag(xml, name):
    m = re.search(r"<%s>(.*?)</%s>" % (name, name), xml, re.S)
    return m.group(1).strip() if m else ""


# --------------------------------------------------------------- endpoint parse
def parse_endpoint(endpoint):
    """Turn the Odoo URL into the four values the device actually wants.

    The device does not take a URL. It takes protocol, host, port and path as
    four separate fields -- which is exactly where people get stuck.
    """
    endpoint = (endpoint or "").strip()
    if not endpoint:
        die("ODOO_ENDPOINT is empty.",
            "Copy the 'Listening Endpoint' from the device form in Odoo.")

    if "://" not in endpoint:
        die("ODOO_ENDPOINT must start with http:// or https://",
            """
            You wrote:  %s

            Correct examples:
              https://mycompany.odoo.com/hikvision/event
              http://192.168.1.50:8069/hikvision/event
            """ % endpoint)

    parts = urllib.parse.urlsplit(endpoint)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        die("ODOO_ENDPOINT must use http:// or https://, not %r." % scheme, "")

    host = parts.hostname or ""
    if not host:
        die("Could not find a host name in ODOO_ENDPOINT.", "")
    if host in ("localhost", "127.0.0.1", "::1"):
        die("ODOO_ENDPOINT points at 'localhost'.",
            """
            The DEVICE dials this address, not your computer, so localhost can
            never work -- to the device, 'localhost' means the device itself.

            Use the address other machines use to reach Odoo, for example:
              http://192.168.1.50:8069/hikvision/event      (your own server)
              https://mycompany.odoo.com/hikvision/event    (Odoo.sh)
            """)

    port = parts.port or (443 if scheme == "https" else 80)
    path = parts.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    path = path.rstrip("/") or "/"

    if "hikvision/event" not in path:
        warn("The path is %r, which does not contain 'hikvision/event'." % path)
        info("That is unusual. Check the Listening Endpoint field in Odoo.")

    # An IP cannot be used on Odoo.sh -- it routes by domain name only.
    looks_like_ip = re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host) is not None
    fmt = "ipaddress" if looks_like_ip else "hostname"
    if looks_like_ip and "odoo.com" in endpoint:
        die("You gave an IP address for an Odoo.sh server.",
            """
            Odoo.sh sits behind a shared proxy that decides which database you
            mean from the DOMAIN NAME. A device pointed at the bare IP cannot
            be routed to your database.

            Use the domain instead, for example:
              https://mycompany.odoo.com/hikvision/event
            """)
    if looks_like_ip and scheme == "https":
        # Cannot prove it is a cloud host from an IP alone, so warn rather than
        # stop -- an IP with HTTPS is almost always a shared/proxied host,
        # where routing is done by domain name and a bare IP will not work.
        warn("You gave an IP address together with https://.")
        info("If this Odoo is cloud-hosted (Odoo.sh or similar), it is behind")
        info("a shared proxy that routes by DOMAIN NAME -- an IP address will")
        info("not reach your database. Use the domain name instead.")
        info("A private IP on your own server or VPN is fine; ignore this.")

    if len(path) > 128:
        die("The URL path is longer than the device allows (128 characters).",
            "Use the short form without the database name, if your Odoo "
            "address already identifies one database (all Odoo.sh projects "
            "do): https://yourdomain/hikvision/event")

    return {"scheme": scheme, "host": host, "port": port,
            "path": path, "fmt": fmt}


def test_endpoint(ep):
    """Check Odoo answers. A 405 is the CORRECT answer here."""
    url = "%s://%s:%s%s" % (ep["scheme"], ep["host"], ep["port"], ep["path"])
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            code = r.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    except Exception as exc:                               # noqa: BLE001
        fail("Could not reach Odoo at %s" % url)
        info("Reason: %s" % exc)
        info("The device will not be able to reach it either.")
        return False

    if code == 405:
        ok("Odoo answered correctly (405 = 'POST only', which is right).")
        return True
    if code == 404:
        fail("Odoo answered 404 -- that address does not exist.")
        info("Is the module installed? Is the database name in the path right?")
        return False
    ok("Odoo answered (HTTP %s)." % code)
    return True


def show(cfg_xml, title):
    print("  %s:" % title)
    fmt = tag(cfg_xml, "addressingFormatType")
    host = tag(cfg_xml, "hostName") or tag(cfg_xml, "ipAddress")
    for label, value in (("Protocol", tag(cfg_xml, "protocolType")),
                         ("Address type", fmt),
                         ("Host / IP", host),
                         ("Port", tag(cfg_xml, "portNo")),
                         ("URL path", tag(cfg_xml, "url")),
                         ("Authentication", tag(cfg_xml,
                                                "httpAuthenticationMethod"))):
        print("      %-16s %s" % (label + ":", value or "(empty)"))


# ------------------------------------------------------------------------ main
def report_odoo_values():
    """Print the two values a Push-only device cannot give Odoo any other way."""
    info_xml = device_call("/ISAPI/System/deviceInfo")
    time_xml = device_call("/ISAPI/System/time")
    mac = tag(info_xml, "macAddress") or "<could not read>"
    localtime = tag(time_xml, "localTime") or ""
    tzstring = tag(time_xml, "timeZone") or "<unknown>"

    # localTime looks like 2026-07-28T00:55:39+08:00. The offset on the tail is
    # what the device stamps on its punches, so that is the one Odoo needs.
    offset = "<could not read>"
    tail = localtime[-6:]
    if len(tail) == 6 and tail[0] in "+-" and tail[3] == ":":
        try:
            hours, mins = int(tail[1:3]), int(tail[4:6])
            value = hours + mins / 60.0
            offset = "%s%g" % (tail[0], value)
        except ValueError:
            pass

    print()
    print("  MAC Address . . . . . %s" % mac)
    print("      Odoo matches an incoming punch to a device by MAC first.")
    print('      Device form -> "MAC Address" field.')
    print()
    print("  Device UTC Offset . . %s" % offset)
    print("      Device clock reads : %s" % (localtime or "<unknown>"))
    print("      Device timezone    : %s" % tzstring)
    print('      Hikvision inverts the sign, so "CST-6:00:00" means GMT+6.')
    print('      Device form -> "Device UTC Offset (Hours)" field.')
    print()
    print("  Check the clock itself is right too, not just the timezone --")
    print("  no timezone setting can fix a device whose actual time is wrong.")


def main():
    ap = argparse.ArgumentParser(
        description="Point a Hikvision terminal at Odoo (HTTP Listening).")
    ap.add_argument("--check", action="store_true",
                    help="show current device setting, change nothing")
    ap.add_argument("--test", action="store_true",
                    help="only check that the Odoo address is reachable")
    ap.add_argument("--time", action="store_true",
                    help="read the device clock and timezone, change nothing")
    args = ap.parse_args()

    head("HIKVISION PUSH SETUP  --  Dot BD Solutions Limited")

    # --time and --check never touch Odoo, so do not ask for its address.
    collect_settings(need_odoo=not (args.time or args.check))

    if args.time:
        head("Device clock")
        report_odoo_values()
        return 0

    ep = parse_endpoint(ODOO_ENDPOINT)

    head("1. Your Odoo address, split into the fields the device wants")
    info("You gave:  %s" % ODOO_ENDPOINT)
    print()
    print("      %-16s %s" % ("Protocol:", ep["scheme"].upper()))
    print("      %-16s %s" % ("Address type:", ep["fmt"]))
    print("      %-16s %s" % ("Host:", ep["host"]))
    print("      %-16s %s" % ("Port:", ep["port"]))
    print("      %-16s %s" % ("URL path:", ep["path"]))

    head("2. Can this computer reach Odoo?")
    reachable = test_endpoint(ep)
    if args.test:
        print()
        sys.exit(0 if reachable else 1)

    head("3. Talking to the device")
    dev = device_call("/ISAPI/System/deviceInfo")
    mac = tag(dev, "macAddress")
    ok("Connected to %s (firmware %s)" % (tag(dev, "model"),
                                          tag(dev, "firmwareVersion")))
    info("Serial: %s" % tag(dev, "serialNumber"))
    info("MAC:    %s" % mac)

    head("4. Current setting on the device")
    before = device_call("/ISAPI/Event/notification/httpHosts/%d" % SLOT)
    show(before, "Right now the device is set to")

    if args.check:
        print()
        info("--check was used, so nothing was changed.")
        print()
        return

    head("5. Writing the new setting")
    host_tag = ("<ipAddress>%s</ipAddress>" if ep["fmt"] == "ipaddress"
                else "<hostName>%s</hostName>") % ep["host"]
    body = (
        "<HttpHostNotification>"
        "<id>%d</id>"
        "<url>%s</url>"
        "<protocolType>%s</protocolType>"
        "<parameterFormatType>json</parameterFormatType>"
        "<addressingFormatType>%s</addressingFormatType>"
        "%s"
        "<portNo>%d</portNo>"
        "<httpAuthenticationMethod>none</httpAuthenticationMethod>"
        "</HttpHostNotification>"
    ) % (SLOT, ep["path"], ep["scheme"].upper(), ep["fmt"], host_tag,
         ep["port"])

    resp = device_call("/ISAPI/Event/notification/httpHosts/%d" % SLOT,
                       method="PUT", body=body)

    # A Hikvision device answers HTTP 200 even when it rejected the request,
    # so the body has to be checked, not the status code.
    if tag(resp, "statusString").lower() not in ("ok", "success"):
        die("The device refused the new setting.",
            "Device said:\n%s" % resp[:500])
    ok("Device accepted the new setting.")

    head("6. Reading it back to be sure")
    after = device_call("/ISAPI/Event/notification/httpHosts/%d" % SLOT)
    show(after, "The device is now set to")

    good = (tag(after, "url") == ep["path"]
            and tag(after, "portNo") == str(ep["port"])
            and (tag(after, "hostName") or tag(after, "ipAddress")) == ep["host"])
    print()
    if good:
        ok("Verified -- the device stored exactly what we sent.")
    else:
        fail("The device stored something different from what we sent.")
        info("Check the values above before punching.")

    head("DONE -- two things left to do in Odoo")
    print("""
  1. Put this MAC address into the "MAC Address" field on the device form
     in Odoo, then save:

           %s

     Odoo recognises an incoming punch by its MAC address. If this field is
     empty, punches arrive and are thrown away, and "Events Received" stays
     at 0.

  2. Make sure each employee has their "Device User ID" set in Odoo
     (HR -> Employees), matching the user number enrolled on the device.
     Otherwise punches arrive but no attendance is created.

     Alternative: switch on "Auto-Create Employees from Unrecognized Punches"
     on the device form, and Odoo will create them on the first punch.

  Then punch once on the device. On the Odoo device form, "Last Pushed Event"
  should update within a few seconds.


  IF NOTHING ARRIVES
  ------------------
  * Ignore the ISUP screen on the device. It is a different protocol, it is
    not used here, and it will always say "Register Status: Offline".

  * Re-run this script with --check to confirm the setting is still there.

  * Make sure the device can reach the internet / your server. It dials OUT,
    so it needs a working gateway and DNS -- check
    Main Menu -> Network -> Wired Network.

  * If Odoo sits behind nginx or Apache, that proxy must pass POST requests
    through to %s rather than answering them itself. Note the device will
    NOT follow a redirect from http to https -- point it at the final
    address directly.

  * Still stuck? Send us the output of:
        python3 configure_push.py --check
""" % (mac or "(could not read -- check the device)", ep["path"]))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(1)
