# DBSL Odoo On-Premise Server Maintenance Guide

**Server:** `dbsl-server`  
**Stack:** Odoo 18, Odoo 19, FastAPI, Nginx, PostgreSQL, Redis/PgBouncer, Cron  
**Prepared:** 2026-07-01

This guide documents the cleanup, cache clearing, log rotation, Nginx fixes, and scheduled automation configured on the server.

---

## 1. Main Services

```bash
odoo.service      # Odoo 18
odoo19.service    # Odoo 19
fastapi.service   # FastAPI app
nginx.service     # Reverse proxy
postgresql.service
redis-server.service
pgbouncer.service # optional, if installed
cron.service      # scheduled tasks
```

Check services:

```bash
sudo systemctl status odoo --no-pager
sudo systemctl status odoo19 --no-pager
sudo systemctl status fastapi --no-pager
sudo systemctl status nginx --no-pager
sudo systemctl status postgresql --no-pager
sudo systemctl status redis-server --no-pager
sudo systemctl status pgbouncer --no-pager 2>/dev/null
sudo systemctl status cron --no-pager
```

Restart main services manually:

```bash
sudo systemctl restart odoo odoo19 fastapi nginx
```

---

## 2. Nginx Fix for Odoo Disconnect/Reconnect

### Problem Found

Odoo was sometimes disconnecting/reconnecting because Nginx used `localhost`:

```nginx
proxy_pass http://localhost:8069;
proxy_pass http://localhost:8072;
```

`localhost` sometimes resolved to IPv6 `::1`, causing errors like:

```text
connect() failed (111: Connection refused) while connecting to upstream
upstream: "http://[::1]:8069/jsonrpc"
```

Nginx also had strict rate limiting:

```text
limiting requests, excess: 20.xxx by zone "odoo_limit"
```

This can block Odoo `/jsonrpc` calls and cause reconnect behavior.

### Fix Applied

File:

```bash
/etc/nginx/sites-enabled/admin.dotbdsolutions.com
```

Replace `localhost` with `127.0.0.1`:

```bash
sudo sed -i 's#http://localhost:8069#http://127.0.0.1:8069#g' /etc/nginx/sites-enabled/admin.dotbdsolutions.com
sudo sed -i 's#http://localhost:8072#http://127.0.0.1:8072#g' /etc/nginx/sites-enabled/admin.dotbdsolutions.com
```

Disable strict Odoo rate limit:

```bash
sudo sed -i 's/^[[:space:]]*limit_req zone=odoo_limit burst=20 nodelay;/# limit_req zone=odoo_limit burst=20 nodelay; # disabled for Odoo jsonrpc stability/' /etc/nginx/sites-enabled/admin.dotbdsolutions.com
```

Test and reload Nginx:

```bash
sudo nginx -t
sudo systemctl reload nginx
```

Verify:

```bash
sudo grep -nEi "localhost:8069|localhost:8072|127.0.0.1:8069|127.0.0.1:8072|limit_req|odoo_limit" /etc/nginx/sites-enabled/admin.dotbdsolutions.com
```

Expected:

```text
proxy_pass http://127.0.0.1:8069;
proxy_pass http://127.0.0.1:8072;
# limit_req zone=odoo_limit burst=20 nodelay; # disabled for Odoo jsonrpc stability
```

---

## 3. Fix Duplicate Nginx Server Block Warning

### Problem

Nginx showed:

```text
conflicting server name "admin.dotbdsolutions.com" on 0.0.0.0:80, ignored
```

Cause: backup file was inside `sites-enabled`:

```bash
/etc/nginx/sites-enabled/admin.dotbdsolutions.com.bak
```

### Fix

```bash
sudo mkdir -p /etc/nginx/backup
sudo mv /etc/nginx/sites-enabled/admin.dotbdsolutions.com.bak /etc/nginx/backup/admin.dotbdsolutions.com.bak 2>/dev/null
sudo nginx -t
sudo systemctl reload nginx
```

Verify:

```bash
sudo grep -RIn "server_name admin.dotbdsolutions.com" /etc/nginx/sites-enabled /etc/nginx/conf.d
```

Expected only one result:

```text
/etc/nginx/sites-enabled/admin.dotbdsolutions.com:3:    server_name admin.dotbdsolutions.com;
```

---

## 4. Manual Odoo Cache Cleanup

Use after code/module changes or cache-related UI issues.

### Stop Odoo

```bash
sudo systemctl stop odoo
sudo systemctl stop odoo19
```

### Clear Python Cache

```bash
sudo find /opt/odoo -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
sudo find /opt/odoo -type f -name "*.pyc" -delete 2>/dev/null

sudo find /opt/odoo19 -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
sudo find /opt/odoo19 -type f -name "*.pyc" -delete 2>/dev/null
```

### Clear Odoo Web Assets from One Database

```bash
sudo -u postgres psql -d YOUR_DB_NAME -c "DELETE FROM ir_attachment WHERE url LIKE '/web/assets/%';"
```

### Clear Odoo Web Assets from All Real Odoo Databases

```bash
for db in $(sudo -u postgres psql -At -c "SELECT datname FROM pg_database WHERE datistemplate = false AND datname NOT IN ('postgres');"); do
  if sudo -u postgres psql -d "$db" -At -c "SELECT to_regclass('public.ir_attachment');" | grep -q ir_attachment; then
    echo "Clearing Odoo assets in database: $db"
    sudo -u postgres psql -d "$db" -c "DELETE FROM ir_attachment WHERE url LIKE '/web/assets/%';"
  fi
done
```

### Optional Session Clear

This logs out active users:

```bash
sudo rm -rf /var/lib/odoo/sessions/* 2>/dev/null
sudo rm -rf /var/lib/odoo19/sessions/* 2>/dev/null
sudo rm -rf /opt/odoo19/.local/share/Odoo/sessions/* 2>/dev/null
```

### Start Services

```bash
sudo systemctl start odoo
sudo systemctl start odoo19
sudo systemctl restart nginx
```

Browser hard refresh:

```text
Ctrl + Shift + R
```

---

## 5. Redis Check

```bash
sudo systemctl status redis-server --no-pager
redis-cli ping
redis-cli INFO keyspace
redis-cli DBSIZE
```

If output shows:

```text
# Keyspace
(integer) 0
```

Redis is empty. Do not clear anything.

Only clear Redis if it is dedicated cache:

```bash
redis-cli FLUSHDB
```

Avoid `FLUSHALL` unless you are fully sure Redis is not used by other apps.

---

## 6. Manual Log Cleanup

### Check Log Sizes

```bash
df -h
sudo du -sh /var/log/odoo* 2>/dev/null
sudo du -sh /var/log/nginx 2>/dev/null
sudo du -sh /var/log/postgresql 2>/dev/null
sudo journalctl --disk-usage
```

### Truncate Huge Active Odoo Logs Safely

Do not delete active log files. Use truncate:

```bash
sudo truncate -s 0 /var/log/odoo/odoo.log
sudo truncate -s 0 /var/log/odoo19/odoo.log
```

Check:

```bash
sudo du -sh /var/log/odoo /var/log/odoo19
ls -lh /var/log/odoo/odoo.log /var/log/odoo19/odoo.log
```

### Clean PostgreSQL Logs

```bash
sudo ls -lh /var/log/postgresql
sudo find /var/log/postgresql -type f \( -name "*.gz" -o -name "*.1" -o -name "*.2" -o -name "*.old" \) -delete
sudo find /var/log/postgresql -type f -name "*.log" -exec truncate -s 0 {} \;
```

### Clean Journal

```bash
sudo journalctl --vacuum-size=500M
```

---

## 7. Odoo Logrotate Setup

File:

```bash
/etc/logrotate.d/odoo-custom
```

Create/replace:

```bash
sudo tee /etc/logrotate.d/odoo-custom >/dev/null <<'LOGROTATE'
/var/log/odoo/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
    create 0644 odoo odoo
}

/var/log/odoo19/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
    create 0644 odoo19 odoo19
}
LOGROTATE
```

Test only:

```bash
sudo logrotate -d /etc/logrotate.d/odoo-custom
```

Force once if needed:

```bash
sudo logrotate -f /etc/logrotate.d/odoo-custom
```

---

## 8. System Journal Permanent Limit

Limit journal to 500MB and 7 days:

```bash
sudo mkdir -p /etc/systemd/journald.conf.d

sudo tee /etc/systemd/journald.conf.d/dbsl-cleanup.conf >/dev/null <<'JOURNALCONF'
[Journal]
SystemMaxUse=500M
MaxRetentionSec=7day
JOURNALCONF

sudo systemctl restart systemd-journald
```

Check:

```bash
sudo journalctl --disk-usage
```

---

## 9. Weekly Safe Cleanup Script

File:

```bash
/usr/local/sbin/dbsl-safe-cleanup.sh
```

Create/replace script:

```bash
sudo tee /usr/local/sbin/dbsl-safe-cleanup.sh >/dev/null <<'SCRIPT'
#!/bin/bash
set -euo pipefail

LOG="/var/log/dbsl-safe-cleanup.log"
exec >> "$LOG" 2>&1

echo ""
echo "===== DBSL Safe Cleanup Started: $(date) ====="

echo "Cleaning journal..."
journalctl --vacuum-size=500M || true

echo "Cleaning apt cache..."
apt-get clean || true
apt-get autoclean || true

echo "Cleaning old temp files..."
find /tmp -mindepth 1 -mtime +2 -delete 2>/dev/null || true
find /var/tmp -mindepth 1 -mtime +7 -delete 2>/dev/null || true

echo "Cleaning Python cache..."
find /opt/odoo /opt/odoo19 -type d -name "__pycache__" -prune -exec rm -rf {} + 2>/dev/null || true
find /opt/odoo /opt/odoo19 -type f -name "*.pyc" -delete 2>/dev/null || true

echo "Cleaning old rotated logs..."
find /var/log/odoo /var/log/odoo19 -type f \( -name "*.gz" -o -name "*.1" -o -name "*.2" -o -name "*.old" \) -mtime +14 -delete 2>/dev/null || true
find /var/log/postgresql -type f \( -name "*.gz" -o -name "*.1" -o -name "*.2" -o -name "*.old" \) -mtime +14 -delete 2>/dev/null || true

echo "Cleaning pip cache..."
rm -rf /root/.cache/pip 2>/dev/null || true
rm -rf /home/adminuser/.cache/pip 2>/dev/null || true

echo "Disk status:"
df -h

echo "Memory status:"
free -h

echo "===== DBSL Safe Cleanup Finished: $(date) ====="
SCRIPT

sudo chmod +x /usr/local/sbin/dbsl-safe-cleanup.sh
```

Test manually:

```bash
sudo /usr/local/sbin/dbsl-safe-cleanup.sh
sudo tail -n 100 /var/log/dbsl-safe-cleanup.log
```

---

## 10. Weekly Cleanup Cron

File:

```bash
/etc/cron.d/dbsl-safe-cleanup
```

Runs every Sunday at 3:30 AM server time:

```bash
sudo tee /etc/cron.d/dbsl-safe-cleanup >/dev/null <<'CRONCLEAN'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

30 3 * * 0 root /usr/local/sbin/dbsl-safe-cleanup.sh
CRONCLEAN
```

Check:

```bash
cat /etc/cron.d/dbsl-safe-cleanup
```

---

## 11. Weekly Service Restart Cron

File:

```bash
/etc/cron.d/dbsl-weekly-service-restart
```

Runs every Sunday at 4:15 AM server time:

```bash
sudo tee /etc/cron.d/dbsl-weekly-service-restart >/dev/null <<'CRONRESTART'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

15 4 * * 0 root systemctl restart odoo odoo19 fastapi nginx >> /var/log/dbsl-weekly-service-restart.log 2>&1
CRONRESTART
```

Check:

```bash
cat /etc/cron.d/dbsl-weekly-service-restart
```

View restart log later:

```bash
sudo tail -n 100 /var/log/dbsl-weekly-service-restart.log
```

Note: if restart succeeds, this log may be empty because `systemctl restart` usually prints nothing.

---

## 12. Cron Check

```bash
sudo systemctl status cron --no-pager
```

If inactive:

```bash
sudo systemctl enable --now cron
```

This message is not a problem:

```text
No MTA installed, discarding output
```

It only means cron cannot email command output. Our cleanup script writes to:

```bash
/var/log/dbsl-safe-cleanup.log
```

---

## 13. FastAPI Heavy AI/OCR Environment Cleanup

Active FastAPI uses:

```bash
/opt/fast_api/venv/bin/uvicorn
```

Old unused heavy environment was:

```bash
/opt/fast_api/fastapi-env
```

It contained heavy AI/OCR packages:

```text
torch
triton
cusparselt
opencv / cv2
easyocr
torchvision
scipy
```

Check active FastAPI service:

```bash
sudo systemctl cat fastapi
ps aux | grep -Ei "fastapi|uvicorn|gunicorn|fast_api" | grep -v grep
```

Safe remove method:

```bash
sudo mv /opt/fast_api/fastapi-env /opt/fast_api/fastapi-env.backup
sudo systemctl restart fastapi
sudo systemctl status fastapi --no-pager
```

If everything works:

```bash
sudo rm -rf /opt/fast_api/fastapi-env.backup
```

Check disk:

```bash
df -h
sudo du -sh /opt/fast_api
```

---

## 14. Check AI / ML / OCR Libraries

System Python:

```bash
python3 -m pip list | grep -Ei "torch|tensorflow|keras|scikit|sklearn|xgboost|lightgbm|catboost|transformers|sentence-transformers|langchain|llama-index|openai|anthropic|faiss|chromadb|opencv|ultralytics|paddle|paddleocr|easyocr|pytesseract|ocrmypdf|tesseract|pdf2image|pymupdf|spacy|nltk|gensim|numpy|pandas|scipy"
```

All virtualenvs under `/opt`:

```bash
for py in $(sudo find /opt \( -path "*/bin/python" -o -path "*/bin/python3" \) 2>/dev/null); do
  echo ""
  echo "======================================"
  echo "Checking: $py"
  echo "======================================"
  sudo "$py" -m pip list 2>/dev/null | grep -Ei "torch|tensorflow|keras|scikit|sklearn|xgboost|lightgbm|catboost|transformers|sentence-transformers|langchain|llama-index|openai|anthropic|faiss|chromadb|opencv|ultralytics|paddle|paddleocr|easyocr|pytesseract|ocrmypdf|tesseract|pdf2image|pymupdf|spacy|nltk|gensim|numpy|pandas|scipy" || echo "No AI/ML/OCR related library found"
done
```

OCR system tools:

```bash
which tesseract
tesseract --version
dpkg -l | grep -Ei "tesseract|ocr|poppler|imagemagick"
```

---

## 15. Odoo Disconnect/Reconnect Diagnostics

Live logs:

```bash
sudo tail -f /var/log/odoo/odoo.log /var/log/odoo19/odoo.log /var/log/nginx/error.log
```

Search Nginx errors:

```bash
sudo grep -Ei "connection refused|limiting requests|upstream timed out|upstream prematurely closed|502|504" /var/log/nginx/error.log
```

Check ports:

```bash
sudo ss -tulnp | grep -Ei "8069|8072|8090|8092|8000|80|443|5432"
```

Check Odoo configs:

```bash
sudo grep -Ei "http_port|xmlrpc_port|gevent_port|longpolling_port|workers|proxy_mode|limit_memory|limit_time|db_host|db_port|logfile|log_level" /etc/odoo.conf /etc/odoo19.conf
```

Check Nginx proxy config:

```bash
sudo nginx -T | grep -nEi "server_name|proxy_pass|upstream|localhost:8069|localhost:8072|localhost:8090|localhost:8092|127.0.0.1:8069|127.0.0.1:8072|limit_req|odoo_limit|websocket|longpolling|gevent"
```

Check memory and OOM:

```bash
free -h
swapon --show
uptime
sudo dmesg -T | grep -Ei "killed process|out of memory|oom" | tail -30
```

---

## 16. Full Health Check Command

```bash
echo "===== TIME ====="
date

echo "===== DISK ====="
df -h

echo "===== MEMORY ====="
free -h
swapon --show
uptime

echo "===== SERVICES ====="
sudo systemctl status odoo --no-pager
sudo systemctl status odoo19 --no-pager
sudo systemctl status fastapi --no-pager
sudo systemctl status nginx --no-pager
sudo systemctl status postgresql --no-pager
sudo systemctl status cron --no-pager

echo "===== PORTS ====="
sudo ss -tulnp | grep -Ei "8069|8072|8090|8092|8000|80|443|5432"

echo "===== NGINX ERROR CHECK ====="
sudo grep -Ei "connection refused|limiting requests|upstream timed out|upstream prematurely closed|502|504" /var/log/nginx/error.log | tail -50

echo "===== LOG SIZES ====="
sudo du -sh /var/log/odoo /var/log/odoo19 /var/log/postgresql /var/log/nginx 2>/dev/null
sudo journalctl --disk-usage
```

---

## 17. Do Not Delete

Never delete Odoo filestore folders unless you intentionally want to remove attachments and have verified backups.

Do **not** delete:

```text
/var/lib/odoo/filestore
/var/lib/odoo19/filestore
/opt/odoo19/.local/share/Odoo/filestore
```

These contain uploaded files, attachments, PDFs, images, documents, and binary data.

Also do not delete PostgreSQL data directories.

---

## 18. Do Not Automate `drop_caches`

Avoid regularly running:

```bash
sync; echo 3 | sudo tee /proc/sys/vm/drop_caches
```

Linux uses RAM as cache intentionally. Clearing it often can make the server slower. Weekly service restart is safer for memory release.

---

## 19. Current Automation Summary

```text
Daily             -> Odoo logrotate handles Odoo logs
Sunday 3:30 AM    -> dbsl-safe-cleanup.sh
Sunday 4:15 AM    -> restart odoo, odoo19, fastapi, nginx
Journal           -> limited to 500MB / 7 days
Nginx             -> localhost replaced with 127.0.0.1 for Odoo proxy
Nginx rate limit  -> disabled for Odoo JSON-RPC stability
```

---

## 20. Quick Future Commands

Manual cleanup:

```bash
sudo /usr/local/sbin/dbsl-safe-cleanup.sh
sudo tail -n 100 /var/log/dbsl-safe-cleanup.log
```

Manual restart:

```bash
sudo systemctl restart odoo odoo19 fastapi nginx
```

Live logs:

```bash
sudo tail -f /var/log/nginx/error.log /var/log/odoo/odoo.log /var/log/odoo19/odoo.log
```

Check cron files:

```bash
cat /etc/cron.d/dbsl-safe-cleanup
cat /etc/cron.d/dbsl-weekly-service-restart
```

Check disk and memory:

```bash
df -h
free -h
swapon --show
```

---

## 21. Recommended Weekly Habit

Once per week, check:

```bash
df -h
sudo systemctl status odoo odoo19 fastapi nginx --no-pager
sudo grep -Ei "connection refused|limiting requests|upstream timed out|502|504" /var/log/nginx/error.log | tail -50
sudo tail -n 100 /var/log/dbsl-safe-cleanup.log
sudo du -sh /var/log/odoo /var/log/odoo19
```

---

## 22. Final Notes

- The reconnect/disconnect issue was mainly caused by Nginx proxying to `localhost`, which sometimes used IPv6 `[::1]`, and strict `odoo_limit` rate limiting.
- The safe fix is to use `127.0.0.1` and avoid strict rate limiting on Odoo `/jsonrpc` routes.
- Logrotate and weekly cleanup prevent logs/caches from filling disk again.
- Weekly service restart helps release memory during off-hours.
- Avoid deleting Odoo filestore or database content.
