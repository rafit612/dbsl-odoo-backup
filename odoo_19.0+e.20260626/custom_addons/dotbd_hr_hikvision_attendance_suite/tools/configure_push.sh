#!/usr/bin/env bash
# =============================================================================
#  Hikvision Event Push setup  —  Linux / macOS
#  Dot BD Solutions Limited  ·  dotbd_hr_hikvision_attendance_suite
# =============================================================================
#
#  WHAT THIS DOES
#  --------------
#  Tells your Hikvision attendance terminal where to send punches, so every
#  scan arrives in Odoo the moment it happens instead of Odoo having to ask
#  the device for them.
#
#  It writes one setting into the device: HTTP Listening (server address, port
#  and URL). Nothing else on the device is touched. You can undo it at any
#  time from the device's own web page.
#
#  WHY RUN THIS INSTEAD OF PRESSING THE BUTTON IN ODOO
#  ---------------------------------------------------
#  Odoo's "Configure Push on Device" button opens a connection FROM Odoo TO
#  the device. That only works when the Odoo server sits on the same network
#  as the device. If your Odoo is hosted online — Odoo.sh, a VPS, any cloud —
#  it cannot see a device sitting behind your office router, so the button
#  will always fail. This script runs from a computer that IS on your network,
#  so it can reach the device, and it tells the device to call the cloud Odoo.
#
#  WHAT YOU NEED
#  -------------
#  * Any Linux or macOS computer connected to the same network/Wi-Fi as the
#    attendance device.
#  * Nothing installed. `curl` and `bash` ship with every Linux and macOS.
#
#  HOW TO USE IT
#  -------------
#  Nothing to edit. Just run it and answer the questions:
#
#      bash configure_push.sh
#
#  Other things you can do:
#      bash configure_push.sh --check   read back what the device has now
#      bash configure_push.sh --test    only check the login works
#      bash configure_push.sh --time    read the device clock and timezone
#
#  You need any Linux or macOS computer on the same network/Wi-Fi as the
#  device. Nothing to install — curl and bash ship with both.
#
#  RUNNING IT UNATTENDED
#  ---------------------
#  Any answer can be pre-supplied as an environment variable, and that
#  question is then not asked:
#
#      DEVICE_IP=192.168.1.100 DEVICE_PASS=secret \
#      ODOO_ENDPOINT=https://mycompany.odoo.com/hikvision/event/mydb \
#      bash configure_push.sh
#
#  Recognised: DEVICE_IP DEVICE_PORT DEVICE_HTTPS DEVICE_USER DEVICE_PASS
#              ODOO_ENDPOINT
#
#  WHAT SUCCESS LOOKS LIKE
#  -----------------------
#      [OK] Device accepted the settings.
#
#  Then walk to the device and punch once. In Odoo, on the device form, the
#  "Last Pushed Event" field should update within a few seconds.
#
# =============================================================================


set -u

ISAPI_PATH="/ISAPI/Event/notification/httpHosts/1"
MODE="${1:-apply}"

say()  { printf '%s\n' "$*"; }
fail() { printf '\n[X] %s\n' "$*" >&2; exit 1; }

# --- Asking questions --------------------------------------------------------
# Prefer the real terminal, so this still works when the script was itself
# piped in (curl ... | bash), where stdin is not a keyboard. Test that /dev/tty
# can actually be OPENED, not merely that it exists: in cron, in some IDE
# terminals and in any session with no controlling terminal it is present but
# opening it fails with "No such device or address", and falling back to stdin
# is then the only way to read an answer at all.
if { : < /dev/tty; } 2>/dev/null; then TTY=/dev/tty; else TTY=/dev/stdin; fi

ask() {  # ask VARNAME "Question" "default"
  local __var="$1" __q="$2" __def="${3:-}" __ans=""
  # Already supplied in the environment? Then do not ask.
  [ -n "${!__var:-}" ] && return 0
  while : ; do
    if [ -n "$__def" ]; then printf '  %s [%s]: ' "$__q" "$__def"
    else printf '  %s: ' "$__q"; fi
    IFS= read -r __ans < "$TTY" || fail "No answer given (no terminal to read from)."
    [ -z "$__ans" ] && __ans="$__def"
    if [ -n "$__ans" ]; then printf -v "$__var" '%s' "$__ans"; return 0; fi
    say "      That one cannot be left empty."
  done
}

ask_secret() {  # ask_secret VARNAME "Question"
  local __var="$1" __q="$2" __ans=""
  [ -n "${!__var:-}" ] && return 0
  while : ; do
    printf '  %s: ' "$__q"
    IFS= read -rs __ans < "$TTY" || fail "No answer given."
    printf '\n'
    if [ -n "$__ans" ]; then printf -v "$__var" '%s' "$__ans"; return 0; fi
    say "      The password cannot be empty."
  done
}

ask_yes_no() {  # ask_yes_no VARNAME "Question" "default"
  local __var="$1" __q="$2" __def="$3" __ans=""
  [ -n "${!__var:-}" ] && return 0
  while : ; do
    printf '  %s (yes/no) [%s]: ' "$__q" "$__def"
    IFS= read -r __ans < "$TTY" || fail "No answer given."
    [ -z "$__ans" ] && __ans="$__def"
    case "$__ans" in
      y|Y|yes|YES|Yes) printf -v "$__var" '%s' 'yes'; return 0 ;;
      n|N|no|NO|No)    printf -v "$__var" '%s' 'no';  return 0 ;;
      *) say "      Please answer yes or no." ;;
    esac
  done
}

command -v curl >/dev/null 2>&1 || fail \
"curl is not installed on this computer.
     Install it with:  sudo apt install curl     (Debian/Ubuntu)
                       sudo dnf install curl     (Fedora/RHEL)
                       sudo pacman -S curl       (Arch)
     macOS already has it."

say ""
say "==========================================================="
say " Hikvision Event Push setup"
say "==========================================================="
say ""
say "Answer the questions below. Press Enter to accept a [default]."
say ""
say "-- The attendance device --------------------------------"
say "   The IP is on the device screen under Settings -> Network,"
say "   and on the device form in Odoo."

DEVICE_IP="${DEVICE_IP:-}";       ask DEVICE_IP "Device IP address"
DEVICE_PORT="${DEVICE_PORT:-}";   ask DEVICE_PORT "Device web port" "80"

# Default the HTTPS answer from the port — 443 almost always means TLS — but
# still ask, because a device can serve HTTPS on any port.
_https_default="no"
[ "$DEVICE_PORT" = "443" ] && _https_default="yes"
DEVICE_HTTPS="${DEVICE_HTTPS:-}"
ask_yes_no DEVICE_HTTPS "Is the device's own web page https://" "$_https_default"

DEVICE_USER="${DEVICE_USER:-}";   ask DEVICE_USER "Device username" "admin"

say "   This is the device WEB password — not a numeric communication"
say "   key, and not your Odoo password. It is not shown as you type."
DEVICE_PASS="${DEVICE_PASS:-}";   ask_secret DEVICE_PASS "Device password"

case "$DEVICE_HTTPS" in
  yes) DEVICE_SCHEME="https"
       # Terminals ship a self-signed certificate whose subject is
       # "tmp_comm.cert" and can never match an IP, so the check has to be
       # skipped. Safe here: your own device on your own network.
       CURL_TLS="-k" ;;
  *)   DEVICE_SCHEME="http";  CURL_TLS="" ;;
esac
DEVICE_URL="${DEVICE_SCHEME}://${DEVICE_IP}:${DEVICE_PORT}"

# --- Where the device should send punches ------------------------------------

if [ "$MODE" = "apply" ]; then
  say ""
  say "-- Your Odoo --------------------------------------------"
  say "   Paste the whole address, exactly as Odoo shows it in the"
  say "   \"Listening Endpoint\" field on the device form:"
  say "       https://mycompany.odoo.com/hikvision/event/mydatabase"
  say "       http://192.168.1.50:8069/hikvision/event/mydatabase"
  say "   It must be an address the DEVICE can reach — never localhost."
  ODOO_ENDPOINT="${ODOO_ENDPOINT:-}"
  ask ODOO_ENDPOINT "Odoo listening endpoint"

  # Split the URL instead of asking five separate questions: fewer chances to
  # get one subtly wrong, and Odoo prints exactly this string for you.
  case "$ODOO_ENDPOINT" in
    http://*)  ODOO_PROTOCOL="HTTP";  _rest="${ODOO_ENDPOINT#http://}" ;;
    https://*) ODOO_PROTOCOL="HTTPS"; _rest="${ODOO_ENDPOINT#https://}" ;;
    *) fail "The endpoint must start with http:// or https://
     You gave: $ODOO_ENDPOINT" ;;
  esac

  _hostport="${_rest%%/*}"
  case "$_rest" in
    */*) ODOO_PATH="/${_rest#*/}" ;;
    *)   ODOO_PATH="" ;;
  esac
  case "$_hostport" in
    *:*) ODOO_HOST="${_hostport%%:*}"; ODOO_PORT="${_hostport##*:}" ;;
    *)   ODOO_HOST="$_hostport"
         if [ "$ODOO_PROTOCOL" = "HTTPS" ]; then ODOO_PORT=443; else ODOO_PORT=80; fi ;;
  esac
  ODOO_PATH="${ODOO_PATH%/}"

  [ -n "$ODOO_HOST" ] || fail "No host found in $ODOO_ENDPOINT"
  [ -n "$ODOO_PATH" ] || fail \
"That endpoint has no path.
     It must end with /hikvision/event/YOUR_DATABASE_NAME — copy the whole
     \"Listening Endpoint\" from Odoo, not just the server address."

  case "$ODOO_HOST" in
    localhost|127.0.0.1|::1)
      fail "Odoo host is \"$ODOO_HOST\".
     That means \"this machine\" to whoever asks, so the device would call
     its own web server. Use the Odoo server's LAN IP or public domain." ;;
  esac

  if [ "${#ODOO_PATH}" -gt 128 ]; then
    fail "The path is ${#ODOO_PATH} characters. The device stores at most 128."
  fi

  # The device keeps the address in <ipAddress> for a literal IP and in
  # <hostName> for a domain, and rejects the wrong one with badXmlContent.
  # Work it out rather than asking — nobody gets this right from a prompt.
  if printf '%s' "$ODOO_HOST" | grep -Eq '^[0-9]{1,3}(\.[0-9]{1,3}){3}$'; then
    ODOO_ADDRESSING="ipaddress"; HOST_TAG="ipAddress"
    if [ "$ODOO_PROTOCOL" = "HTTPS" ]; then
      fail "HTTPS cannot be used with a bare IP address — the device refuses it,
     because no certificate can match an IP. Use a domain name, or an
     http:// endpoint."
    fi
  else
    ODOO_ADDRESSING="hostname"; HOST_TAG="hostName"
  fi
fi

ODOO_SCHEME="$(printf '%s' "${ODOO_PROTOCOL:-HTTP}" | tr 'A-Z' 'a-z')"

say ""
say "-- Confirm ----------------------------------------------"
say "  Device : ${DEVICE_URL}   (user ${DEVICE_USER})"
if [ "$MODE" = "apply" ]; then
  say "  Odoo   : ${ODOO_SCHEME}://${ODOO_HOST}:${ODOO_PORT}${ODOO_PATH}"
  say "  Address type sent to the device: ${ODOO_ADDRESSING}"
  say ""
  CONFIRM="${CONFIRM:-}"
  ask_yes_no CONFIRM "Write these settings to the device now" "yes"
  [ "$CONFIRM" = "yes" ] || fail "Cancelled. Nothing was sent to the device."
fi
say ""

# --- Talk to the device -----------------------------------------------------

# A Hikvision device answers HTTP 200 even when it refuses the request, and
# puts the real outcome in the body. So we always read the body.
call() {  # call METHOD PATH [BODY]
  local method="$1" path="$2" body="${3:-}"
  if [ -n "$body" ]; then
    curl --digest -u "${DEVICE_USER}:${DEVICE_PASS}" ${CURL_TLS} \
         -sS --max-time 20 -w '\nHTTPSTATUS:%{http_code}\n' \
         -X "$method" "${DEVICE_URL}${path}" \
         -H 'Content-Type: application/xml' \
         --data-binary "$body" 2>&1
  else
    curl --digest -u "${DEVICE_USER}:${DEVICE_PASS}" ${CURL_TLS} \
         -sS --max-time 20 -w '\nHTTPSTATUS:%{http_code}\n' \
         -X "$method" "${DEVICE_URL}${path}" 2>&1
  fi
}

diagnose() {  # diagnose RESPONSE
  local out="$1"
  case "$out" in
    *"401"*|*"Unauthorized"*|*"userName or password error"*)
      say "     The device refused the login."
      say "     Check DEVICE_USER and DEVICE_PASS. Note that Hikvision locks"
      say "     the account for a few minutes after several wrong tries — if"
      say "     you are sure the password is right, wait 5 minutes." ;;
    *"Failed to connect"*|*"Connection refused"*|*"timed out"*|*"Could not resolve"*)
      say "     This computer cannot reach the device at ${DEVICE_URL}."
      say "     • Is DEVICE_IP correct? Check it on the device screen under"
      say "       Settings → Network."
      say "     • Is this computer on the same network/Wi-Fi as the device?"
      say "     • Many guest Wi-Fi networks block device-to-device traffic."
      say "       Try a wired connection or the main Wi-Fi." ;;
    *"certificate subject name"*|*"SSL certificate problem"*|*"unable to get local issuer"*)
      say "     The device's certificate could not be verified."
      say "     Set DEVICE_HTTPS=\"yes\" in the settings block — that adds"
      say "     curl's -k, which skips the check. Hikvision terminals ship a"
      say "     self-signed certificate that can never match an IP address." ;;
    *"wrong version number"*|*"record layer failure"*)
      say "     Protocol mismatch: this looks like an HTTP port being spoken"
      say "     to over HTTPS, or the reverse. Flip DEVICE_HTTPS and check"
      say "     DEVICE_PORT (80 is normally http, 443 https)." ;;
    *badXmlContent*)
      say "     The device rejected the address format. Almost always this"
      say "     means ODOO_ADDRESSING does not match ODOO_HOST — use"
      say "     ipaddress for 192.168.x.x, hostname for a domain name." ;;
    *notSupport*|*invalidOperation*)
      say "     This device firmware does not support HTTP Listening."
      say "     Use Direct (ISAPI) connection mode in Odoo instead." ;;
  esac
}

# Pull one XML tag out of a response, without needing a parser.
tag() {  # tag NAME TEXT
  printf '%s' "$2" | sed -n "s/.*<$1>\\([^<]*\\)<\\/$1>.*/\\1/p" | head -1
}

# The two values that have to be typed into Odoo by hand in a Push-only setup.
report_odoo_values() {
  local info time_out mac localtime tzstring offset sign hours mins
  info="$(call GET /ISAPI/System/deviceInfo)"
  mac="$(tag macAddress "$info")"
  time_out="$(call GET /ISAPI/System/time)"
  localtime="$(tag localTime "$time_out")"
  tzstring="$(tag timeZone "$time_out")"

  # localTime looks like 2026-07-28T00:55:39+08:00 — the offset on the end is
  # what the device stamps on its punches, so that is the one Odoo needs.
  offset=""
  case "$localtime" in
    *+??:??) sign="+"; hours="${localtime: -5:2}"; mins="${localtime: -2}" ;;
    *-??:??) sign="-"; hours="${localtime: -5:2}"; mins="${localtime: -2}" ;;
  esac
  if [ -n "${hours:-}" ]; then
    hours="$((10#$hours))"; mins="$((10#$mins))"
    if [ "$mins" -eq 0 ]; then offset="${sign}${hours}"
    else offset="${sign}$(awk "BEGIN{printf \"%g\", $hours + $mins/60}")"; fi
  fi

  say ""
  say "===================================================================="
  say " COPY THESE TWO VALUES INTO ODOO"
  say "===================================================================="
  say ""
  say "  MAC Address . . . . . ${mac:-<could not read>}"
  say "      Odoo matches an incoming punch to a device by MAC first."
  say "      Device form -> \"MAC Address\" field."
  say ""
  say "  Device UTC Offset . . ${offset:-<could not read>}"
  say "      Device clock reads : ${localtime:-<unknown>}"
  say "      Device timezone    : ${tzstring:-<unknown>}  (Hikvision inverts"
  say "                           the sign; ${tzstring:-CST-8:00:00} means GMT${offset:-+8})"
  say "      Device form -> \"Device UTC Offset (Hours)\" field."
  say "      Only used for punches that arrive without an offset, but for"
  say "      those it decides the hour they land on."
  say ""
  say "  Check the clock itself is right too, not just the timezone --"
  say "  no timezone setting can fix a device whose actual time is wrong."
  say "===================================================================="
}

# --- --time : read the clock and the two values Odoo needs ------------------

if [ "$MODE" = "--time" ]; then
  say "Reading the device clock..."
  report_odoo_values
  exit 0
fi

if [ "$MODE" = "--test" ]; then
  say "Checking the device login..."
  OUT="$(call GET /ISAPI/System/deviceInfo)"
  case "$OUT" in
    *"<deviceName>"*|*"<model>"*)
      MODEL="$(printf '%s' "$OUT" | sed -n 's/.*<model>\([^<]*\)<\/model>.*/\1/p')"
      say "[OK] Connected. Device model: ${MODEL:-unknown}"
      report_odoo_values
      exit 0 ;;
    *)
      say "[X] Could not read the device information."
      diagnose "$OUT"
      say ""
      say "Raw reply:"; say "$OUT"
      exit 1 ;;
  esac
fi

# --- --check : read back the current settings -------------------------------

if [ "$MODE" = "--check" ]; then
  say "Reading the current HTTP Listening settings..."
  OUT="$(call GET /ISAPI/Event/notification/httpHosts)"
  case "$OUT" in
    *HttpHostNotification*)
      say "[OK] The device currently has:"
      say ""
      printf '%s\n' "$OUT" | sed 's/></>\n</g' \
        | grep -E '<(id|url|protocolType|addressingFormatType|ipAddress|hostName|portNo)>' \
        | sed 's/^/     /'
      exit 0 ;;
    *)
      say "[X] Could not read the settings."
      diagnose "$OUT"
      say ""
      say "Raw reply:"; say "$OUT"
      exit 1 ;;
  esac
fi

# --- default : write the settings -------------------------------------------

BODY="<?xml version=\"1.0\" encoding=\"UTF-8\"?><HttpHostNotification version=\"2.0\" xmlns=\"http://www.isapi.org/ver20/XMLSchema\"><id>1</id><url>${ODOO_PATH}</url><protocolType>${ODOO_PROTOCOL}</protocolType><parameterFormatType>XML</parameterFormatType><addressingFormatType>${ODOO_ADDRESSING}</addressingFormatType><${HOST_TAG}>${ODOO_HOST}</${HOST_TAG}><portNo>${ODOO_PORT}</portNo><httpAuthenticationMethod>none</httpAuthenticationMethod></HttpHostNotification>"

say "Writing the settings into the device..."
OUT="$(call PUT "$ISAPI_PATH" "$BODY")"

case "$OUT" in
  *"<statusString>OK</statusString>"*)
    say ""
    say "[OK] Device accepted the settings."
    report_odoo_values
    say ""
    say "Now go and punch once on the device."
    say "In Odoo, open the device form — \"Last Pushed Event\" should update"
    say "within a few seconds. If it does not, your Odoo server is not"
    say "reachable at ${ODOO_SCHEME}://${ODOO_HOST}:${ODOO_PORT} from the device"
    say "network; check firewalls and port forwarding."
    exit 0 ;;
  *)
    say ""
    say "[X] The device did not accept the settings."
    diagnose "$OUT"
    say ""
    say "Raw reply:"; say "$OUT"
    say ""
    say "Send the lines above to support@dotbdsolutions.com and we will tell"
    say "you what to change."
    exit 1 ;;
esac
