#!/usr/bin/env bash
# DBSL server (167.99.73.66) performance pass, 2026-09-25.
# dbsl_odoo2 (odoo20) is the priority instance; odoo19 (eLearning) yields to it.
# Run ON the server:  sudo bash apply.sh     (Odoo + PostgreSQL restart: ~30 s downtime)
set -euo pipefail
cd "$(dirname "$0")"
TS=$(date +%Y%m%d-%H%M); B=/var/backups/perf-$TS; mkdir -p $B
NG=/etc/nginx/sites-enabled/admin.dotbdsolutions.com; NGR=$(readlink -f $NG)

# 0. backups
cp -p /etc/odoo19.conf /etc/odoo20.conf $B/
cp -p "$NGR" $B/nginx_site.conf
cp -rp /etc/postgresql/18/main/conf.d $B/pg_conf.d
sudo -u postgres pg_dump -Fc dbsl_odoo2 > $B/dbsl_odoo2.dump
sudo -u postgres pg_dump -Fc odoo19version > $B/odoo19version.dump
echo "backups in $B"

# 1. odoo19 (low priority): memory caps + one cron thread
set_opt() { f=$1; k=$2; v=$3
  if grep -qE "^$k\s*=" $f; then sed -i -E "s|^$k\s*=.*|$k = $v|" $f; else echo "$k = $v" >> $f; fi; }
set_opt /etc/odoo19.conf limit_memory_soft 536870912     # 512 MB: worker recycled after the request
set_opt /etc/odoo19.conf limit_memory_hard 805306368     # 768 MB: worker killed
set_opt /etc/odoo19.conf max_cron_threads 1

# 2. CPU / IO priority: odoo20 first
mkdir -p /etc/systemd/system/odoo20.service.d /etc/systemd/system/odoo19.service.d
printf '[Service]\n# dbsl_odoo2 is the priority instance on this box\nCPUWeight=300\nIOWeight=300\n' > /etc/systemd/system/odoo20.service.d/priority.conf
printf '[Service]\n# eLearning yields to dbsl_odoo2 when both are busy\nCPUWeight=50\nIOWeight=50\nNice=5\n' > /etc/systemd/system/odoo19.service.d/priority.conf

# 3. kernel: prefer dropping file cache over swapping Odoo out
printf '# Odoo workers are latency-sensitive; drop cache before swapping them\nvm.swappiness = 10\n' > /etc/sysctl.d/60-odoo.conf
sysctl -q -p /etc/sysctl.d/60-odoo.conf

# 4. PostgreSQL (needs a restart for pg_stat_statements)
cat > /etc/postgresql/18/main/conf.d/20-perf.conf <<'PG'
# 2026-09-25 performance pass (same choices as the Maryland box)
jit = off                                   # Odoo's many short queries lose more to JIT than they gain
shared_preload_libraries = 'pg_stat_statements'
pg_stat_statements.track = top
idle_in_transaction_session_timeout = '10min'
max_wal_size = 2GB
autovacuum_vacuum_cost_limit = 1000
PG
chown postgres:postgres /etc/postgresql/18/main/conf.d/20-perf.conf

# 5. weekly maintenance (reindex concurrently + vacuum analyze; never VACUUM FULL)
install -m 755 pg-maint.sh /usr/local/sbin/pg-maint.sh
install -m 644 pg-maint.service /etc/systemd/system/pg-maint.service
install -m 644 pg-maint.timer /etc/systemd/system/pg-maint.timer
touch /var/log/pg-maint.log && chown postgres:postgres /var/log/pg-maint.log

# 6. restart in order: Odoo down, PostgreSQL, Odoo up (priority instance first)
systemctl daemon-reload
systemctl stop odoo19 odoo20
systemctl restart postgresql@18-main
for db in dbsl_odoo2 odoo19version; do sudo -u postgres psql -d $db -qc "CREATE EXTENSION IF NOT EXISTS pg_stat_statements"; done
systemctl start odoo20; sleep 8; systemctl start odoo19
systemctl enable --now pg-maint.timer

# 7. nginx: compress JS/CSS/JSON on the Cloudflare <-> origin hop
if ! grep -q "gzip_types" "$NGR"; then
  sed -i '0,/client_max_body_size 500M;/s//client_max_body_size 500M;\n\n    # compress text for the Cloudflare <-> origin hop (added 2026-09-25)\n    gzip on;\n    gzip_proxied any;\n    gzip_vary on;\n    gzip_min_length 1100;\n    gzip_types text\/css text\/plain text\/xml application\/xml application\/json application\/javascript text\/javascript image\/svg+xml;/' "$NGR"
fi
if nginx -t; then systemctl reload nginx; echo "nginx reloaded"; else cp $B/nginx_site.conf "$NGR"; echo "nginx test FAILED - restored"; fi

# 8. verify
sleep 5
systemctl is-active odoo20 odoo19 postgresql@18-main pg-maint.timer
sudo -u postgres psql -Atc "SELECT name||'='||setting FROM pg_settings WHERE name IN ('jit','shared_preload_libraries','idle_in_transaction_session_timeout','max_wal_size')"
sysctl vm.swappiness
systemctl show odoo20 odoo19 -p CPUWeight | paste - -
curl -s -o /dev/null -w "odoo20 login %{http_code}\n" http://127.0.0.1:8100/web/login
curl -s -o /dev/null -w "odoo19 login %{http_code}\n" http://127.0.0.1:8090/web/login
curl -s -o /dev/null -w "public dbsl %{http_code}\n" https://admin.dotbdsolutions.com/web/login
free -m | awk 'NR==2{print "RAM avail",$7"MB"} NR==3{print "swap used",$3"MB"}'
