# Combining ZKTeco + Hikvision modules

Practical playbook for the model de-duplication and vendor-unification work
described in [PLAN.md](../../../PLAN.md). Load this when doing the actual
merge work, not just planning it.

## Finding every module-qualified string before you merge a model

Don't merge a shared model by eyeballing it. For each of the 36 collision
models, before deleting either source copy:

```bash
# XML-ID references (env.ref, ir.model.data)
grep -rn "dotbd_hr_zk_attendance_suite\.\|dotbd_hr_hikvision_attendance_suite\." \
  <module_file.py>

# config-parameter keys — these fail SILENTLY on mismatch, get_param()
# just returns the default. Grep separately, don't trust the env.ref() grep
# to have caught these too.
grep -rn "get_param(\|set_param(" <module_file.py>
```

Build the checklist of strings to repoint *before* writing the merged file,
not while writing it — it's easy to fix the ones you notice and miss the
ones you don't, and a missed `get_param()` key produces a bug that looks
like "the setting silently reset to default" weeks later, not an install-time
error.

## Testing a de-duplicated model didn't drop a field

After merging a model that existed in both source modules, diff the field
list against both originals:

```bash
python3 -c "
import ast
def fields(path):
    tree = ast.parse(open(path).read())
    return {n.targets[0].id for n in ast.walk(tree)
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
zk = fields('path/to/zk/models/whatever.py')
hik = fields('path/to/hikvision/models/whatever.py')
merged = fields('models/whatever.py')
print('dropped from zk:', zk - merged)
print('dropped from hik:', hik - merged)
"
```
Anything reported "dropped" needs a deliberate decision (vendor-specific,
kept side by side) — not a silent omission.

## `biometric.device.details` vendor dispatch pattern

Follow the shape already used by Hikvision's `_get_isapi()` context manager,
just gated by vendor:

```python
def action_test_connection(self):
    self.ensure_one()
    if self.vendor == 'hikvision':
        return self._hik_test_connection()
    return self._zk_test_connection()  # existing pyzk logic, unchanged
```

Write the dispatcher, then grep the OLD single-vendor model for every public
`action_*`/`_cron_*`/`button`-bound method — each one either needs a
dispatch branch or a documented reason it's vendor-agnostic (rare — most
aren't). Missing a branch doesn't error, it just silently runs the wrong
vendor's code path or crashes on a field that doesn't apply — test both
vendors explicitly, per CLAUDE.md rule 3.

## Checking for controller route collisions before merging

```bash
grep -rn "@http.route" \
  ../dotbd_hr_zk_attendance_suite/controllers/*.py \
  ../dotbd_hr_hikvision_attendance_suite/controllers/*.py \
  | grep -oP "route\(\['[^]]+'\]" | sort | uniq -d
```
Anything printed here is a route both modules define — merge those into one
implementation before bringing both controller files into this module.
Everything else can be brought in vendor-prefixed and unchanged.

## Recomputing the QWeb `template_id` budget

```
report_dotbd_hr_zkteco_hikvision_<template_id>
```
Count the fixed prefix length for *this* module name, subtract from 63
(Postgres identifier limit), and that's the max length for `template_id` —
don't reuse the "20 chars" number from the Hikvision module's CLAUDE.md
without recomputing it; the module name length changed.

## Fresh-install test loop

```bash
createdb -h /tmp -U odoo zkhik_test
cd <odoo-source-root>
../venv/bin/python -m odoo -d zkhik_test --db_host=/tmp --db_user=odoo \
    --addons-path=<scratch-addons>,./odoo/addons \
    -i dotbd_hr_zkteco_hikvision \
    --stop-after-init --log-level=warn --without-demo=1 --max-cron-threads=0
psql -h /tmp -U odoo -d zkhik_test -c \
  "select name,state from ir_module_module where name='dotbd_hr_zkteco_hikvision';"
```
Run this after every phase in TODO.md, not just at the end — a merge project
like this one accumulates load-order and reference bugs that `-u` on a
long-lived test database will not reproduce.
