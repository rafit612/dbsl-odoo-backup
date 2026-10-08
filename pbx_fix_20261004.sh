#!/usr/bin/env bash
# Run as root on the PBX server (161.248.188.68). The new files must already be
# in /root/dotbd-new (app.py, odoo-ai-agent.py, VERSION). Everything it replaces
# is copied to /root/dotbd-backup-20261004 first.
set -euo pipefail
T=dot-bd-solutions-limited-aaab59
C=/etc/dotbd-voip-middleware/tenants/$T
D=/var/lib/dotbd-voip-middleware/tenants/$T
L=/usr/lib/dotbd-voip-middleware
B=/root/dotbd-backup-20261004
U=$(systemctl show -p FragmentPath "dotbd-ai@$T.service" | cut -d= -f2)
A="asterisk -C $C/asterisk.conf"

python3 -m py_compile /root/dotbd-new/app.py /root/dotbd-new/odoo-ai-agent.py
mkdir -p "$B"
cp -p "$L/app.py" "$L/assets/odoo-ai-agent.py" "$L/VERSION" "$U" "$C/musiconhold.conf" "$C/extensions.generated.conf" "$B/"

echo "1. remove the ring test from the dialplan"
cp -p /root/extensions.generated.conf.before-ring-test "$C/extensions.generated.conf"

echo "2. open the audio (RTP) ports"
ufw allow 10000:10999/udp comment "Dot BD VoIP RTP audio"

echo "3. middleware + phone agent files"
install -o root -g dotbd-voip -m 0640 /root/dotbd-new/app.py "$L/app.py"
install -o root -g dotbd-voip -m 0640 /root/dotbd-new/odoo-ai-agent.py "$L/assets/odoo-ai-agent.py"
install -o root -g dotbd-voip -m 0640 /root/dotbd-new/VERSION "$L/VERSION"

echo "4. caller-name lookup: start it with the agent"
grep -q -- "--directory-port" "$U" || sed -i 's#odoo-ai-agent.py --port ${AI_PORT} #odoo-ai-agent.py --port ${AI_PORT} --directory-port ${DIRECTORY_PORT} --contacts-file /var/lib/dotbd-voip-middleware/tenants/%i/contacts.json #' "$U"

echo "5. hold-music class used by the dialplan"
grep -q '^\[dotbd_hold\]' "$C/musiconhold.conf" || printf '[dotbd_hold]\nmode=files\ndirectory=%s/moh\nrandom=yes\n' "$D" >> "$C/musiconhold.conf"

systemctl daemon-reload
systemctl restart dotbd-middleware.service "dotbd-ai@$T.service"
sleep 4
$A -rx "dialplan reload" | tail -1
$A -rx "moh reload" | tail -1
sleep 2

echo "== checks"
systemctl is-active dotbd-middleware.service "dotbd-ai@$T.service" "dotbd-asterisk@$T.service" | tr '\n' ' '; echo
$A -rx "moh show classes" | grep -i "class:"
echo "registered with carrier: $($A -rx 'pjsip show registrations' | grep -c Registered)"
echo "ring test lines left: $(grep -c 'same => n,Ringing()' "$C/extensions.generated.conf" || true)"
ss -ltn | grep -E ':9200 |:9100 |:8787 ' | awk '{print $4}' | tr '\n' ' '; echo
curl -s -o /dev/null -w 'middleware http %{http_code}\n' http://127.0.0.1:8787/login
tail -2 "$D/log/ai-agent.log" | cut -c1-120

# Undo: cp -p $B/app.py $B/VERSION $L/ ; cp -p $B/odoo-ai-agent.py $L/assets/ ; cp -p $B/musiconhold.conf $C/ ;
#       cp -p $B/$(basename "$U") "$U" ; systemctl daemon-reload ; systemctl restart dotbd-middleware.service "dotbd-ai@$T.service"
