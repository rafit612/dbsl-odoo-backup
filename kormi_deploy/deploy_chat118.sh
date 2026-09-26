#!/bin/bash
# Run ON the server (adminuser@167.99.73.66), next to dotbd_kormi_chat_20.0.1.1.8.tgz:
#   bash deploy_chat118.sh
# Backs up the database and the current module first; then stop, update, start.
set -e
cd "$(dirname "$0")"
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p ~/kormi_backups
sudo -u postgres pg_dump -Fc dbsl_odoo2 > ~/kormi_backups/dbsl_odoo2_before_chat118_$TS.dump
sudo tar czf ~/kormi_backups/dotbd_kormi_chat_before_118_$TS.tgz -C /opt/odoo20/custom_addons dotbd_kormi_chat
echo "backups in ~/kormi_backups:"; ls -la ~/kormi_backups | tail -2
sudo systemctl stop odoo20
rm -rf /tmp/chat_new && mkdir /tmp/chat_new && tar xzf dotbd_kormi_chat_20.0.1.1.8.tgz -C /tmp/chat_new
sudo rsync -a --delete /tmp/chat_new/dotbd_kormi_chat/ /opt/odoo20/custom_addons/dotbd_kormi_chat/
sudo chown -R odoo20:odoo20 /opt/odoo20/custom_addons/dotbd_kormi_chat
sudo -u odoo20 /opt/odoo20/venv/bin/python3 /opt/odoo20/odoo/odoo-bin -c /etc/odoo20.conf \
  -d dbsl_odoo2 -u dotbd_kormi_chat --stop-after-init --no-http --logfile=/tmp/kormi_update.log || true
sudo systemctl start odoo20
grep -E "Modules loaded|ERROR|CRITICAL" /tmp/kormi_update.log | tail -3
sleep 8; systemctl is-active odoo20
# Undo, if ever needed:
#   sudo systemctl stop odoo20
#   sudo rm -rf /opt/odoo20/custom_addons/dotbd_kormi_chat
#   sudo tar xzf ~/kormi_backups/dotbd_kormi_chat_before_118_<TS>.tgz -C /opt/odoo20/custom_addons
#   sudo -u postgres pg_restore -c -d dbsl_odoo2 ~/kormi_backups/dbsl_odoo2_before_chat118_<TS>.dump
#   sudo systemctl start odoo20
