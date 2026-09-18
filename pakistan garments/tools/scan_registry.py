"""Report every ORM smell Odoo warns about (mixed store / compute_sudo on one compute method, duplicate field
labels), across every model this module defines or extends.

    ../venv/bin/python -m odoo shell -c ../odoo.conf -d <db> ... < tools/scan_registry.py
"""
from collections import defaultdict
env = env  # noqa
issues = []
models = [name for name in env.registry if name.startswith('garment.')] + [
    'product.template', 'product.product', 'sale.order', 'purchase.order', 'purchase.order.line',
    'stock.picking', 'stock.location', 'mrp.production', 'project.task', 'res.company']
for model_name in sorted(set(models)):
    model = env[model_name]
    # a) one compute method feeding both stored and unstored fields (or different compute_sudo)
    by_compute = defaultdict(list)
    for field in model._fields.values():
        if field.compute and isinstance(field.compute, str):
            by_compute[field.compute].append(field)
    for compute, fields_ in by_compute.items():
        if len({f.store for f in fields_}) > 1:
            issues.append(f"{model_name}.{compute}: mixed store -> " +
                          ", ".join(f"{f.name}({'stored' if f.store else 'screen'})" for f in fields_))
        if len({f.compute_sudo for f in fields_}) > 1:
            issues.append(f"{model_name}.{compute}: mixed compute_sudo -> " +
                          ", ".join(f"{f.name}({f.compute_sudo})" for f in fields_))
    # b) two fields with the same label on the same model (only fields this module adds)
    labels = defaultdict(list)
    for field in model._fields.values():
        if field.string and field._module == 'dotbd_garment_planning':
            labels[field.string].append(field.name)
    for label, names in labels.items():
        if len(names) > 1:
            issues.append(f"{model_name}: duplicate label '{label}' on {', '.join(sorted(names))}")
print("SCAN RESULT:", len(issues), "issue(s)")
print('\n'.join(sorted(issues)) if issues else 'clean')
