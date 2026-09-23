S -u postgres psql -d dbsl_odoo2 -F'|' -A <<'EOF'
UPDATE hr_work_entry_type SET active = true, write_date = now() WHERE id IN (1,2,3,6,10) AND country_id IS NULL;
SELECT id, name->>'en_US', active FROM hr_work_entry_type WHERE id IN (1,2,3,6,10);
EOF
