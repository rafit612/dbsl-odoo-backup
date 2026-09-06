---
name: odoo-module-builder
description: Use when creating, modifying, or scaffolding Odoo 17 modules, models, views, QWeb templates, security rules, theme addons, or any custom development inside an Odoo project
---

# Odoo Module Builder

Build Odoo 17 Community modules fast and correctly. Enforces conventions, catches common mistakes, and provides patterns for models, views, security, eCommerce, and migrations.

**Announce at start:** "Using the odoo-module-builder skill to guide Odoo module development."

## When to Use

```dot
digraph when {
    "Working in an Odoo project?" [shape=diamond];
    "Building/modifying module code?" [shape=diamond];
    "Connecting to external systems?" [shape=diamond];
    "Use this skill" [shape=box];
    "Use odoo-integrations" [shape=box];
    "Skip" [shape=box];

    "Working in an Odoo project?" -> "Building/modifying module code?" [label="yes"];
    "Working in an Odoo project?" -> "Skip" [label="no"];
    "Building/modifying module code?" -> "Use this skill" [label="yes"];
    "Building/modifying module code?" -> "Connecting to external systems?" [label="no"];
    "Connecting to external systems?" -> "Use odoo-integrations" [label="yes"];
    "Connecting to external systems?" -> "Skip" [label="no"];
}
```

- Creating a new Odoo module or addon
- Adding/modifying models, fields, or business logic
- Writing or editing XML views (form, tree, kanban, search)
- Building QWeb templates, website pages, or snippets
- Setting up security (access rights, record rules, groups)
- Creating data files, demo data, or scheduled actions
- Writing migration scripts
- Building or modifying eCommerce themes/SCSS

## Module Scaffolding

Every module starts with this structure:

```
module_name/
  __init__.py              # imports models, controllers, wizards
  __manifest__.py          # module metadata
  models/
    __init__.py            # imports all model files
    model_name.py
  views/
    model_name_views.xml
  security/
    ir.model.access.csv
  data/                    # optional: default data, cron jobs
  controllers/             # optional: HTTP controllers
    __init__.py
  wizards/                 # optional: transient models
    __init__.py
  static/                  # optional: web assets
    description/
      icon.png
    src/
      scss/
      js/
      img/
  migrations/              # optional: version migration scripts
    17.0.1.0.1/
      pre-migrate.py
      post-migrate.py
```

### `__manifest__.py` Template

```python
{
    'name': 'Module Title',
    'version': '17.0.1.0.0',
    'category': 'Category',
    'summary': 'One-line summary',
    'description': """Long description if needed.""",
    'author': 'Your Name',
    'depends': ['base'],  # always list dependencies
    'data': [
        'security/ir.model.access.csv',
        # 'views/model_name_views.xml',
        # 'data/data.xml',
    ],
    'assets': {
        # 'web.assets_frontend': [
        #     '/module_name/static/src/scss/style.scss',
        # ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
```

### `__init__.py` Import Chain

**This is the #1 missed step. Every package directory MUST have `__init__.py`.**

```python
# Top-level __init__.py
from . import models
from . import controllers  # if exists
from . import wizards      # if exists

# models/__init__.py
from . import model_name

# controllers/__init__.py
from . import main

# wizards/__init__.py
from . import wizard_name
```

## ORM Patterns

### Model Definition

```python
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class ModelName(models.Model):
    _name = 'module.model'
    _description = 'Human Readable Name'  # REQUIRED
    _inherit = ['mail.thread', 'mail.activity.mixin']  # chatter support
    _order = 'sequence, id'

    name = fields.Char(string='Name', required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
    ], default='draft', tracking=True)

    # Computed field
    display_name = fields.Char(compute='_compute_display_name', store=True)

    @api.depends('name', 'state')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.name} ({record.state})"

    # Constraint
    @api.constrains('name')
    def _check_name(self):
        for record in self:
            if record.name and len(record.name) < 3:
                raise ValidationError(_("Name must be at least 3 characters."))
```

### Common Mixins

| Mixin | Purpose | When to Use |
|-------|---------|-------------|
| `mail.thread` | Chatter, followers, messaging | Almost always for business objects |
| `mail.activity.mixin` | Activity scheduling | When tasks/follow-ups needed |
| `portal.mixin` | Portal access for external users | Customer-facing records |
| `image.mixin` | Image handling with resize | Products, contacts with images |

### Transient Models (Wizards)

```python
class MyWizard(models.TransientModel):
    _name = 'module.my_wizard'
    _description = 'My Wizard'
    # Auto-cleaned by ir.cron — no manual cleanup needed
    # Use for user-facing dialogs that process and discard
```

### Recordset Best Practices

```python
# Iterate — never assume single record
for record in self:
    record.do_something()

# Use ensure_one() only when you expect exactly one
self.ensure_one()

# Filtering and mapping
active_records = self.filtered(lambda r: r.active)
names = self.mapped('name')
partner_ids = self.mapped('partner_id.id')

# Batch operations — prefer over loops
self.write({'state': 'done'})  # updates all records at once
```

## Views & XML

### Form View

```xml
<record id="module_model_view_form" model="ir.ui.view">
    <field name="name">module.model.form</field>
    <field name="model">module.model</field>
    <field name="arch" type="xml">
        <form string="Model">
            <header>
                <button name="action_confirm" type="object" string="Confirm"
                        class="btn-primary" states="draft"/>
                <field name="state" widget="statusbar"
                       statusbar_visible="draft,confirmed,done"/>
            </header>
            <sheet>
                <group>
                    <group>
                        <field name="name"/>
                    </group>
                    <group>
                        <field name="company_id"/>
                    </group>
                </group>
            </sheet>
            <div class="oe_chatter">
                <field name="message_follower_ids"/>
                <field name="activity_ids"/>
                <field name="message_ids"/>
            </div>
        </form>
    </field>
</record>
```

### View Inheritance (XPath)

```xml
<record id="module_inherited_view" model="ir.ui.view">
    <field name="name">module.inherited.form</field>
    <field name="model">existing.model</field>
    <field name="inherit_id" ref="other_module.view_xml_id"/>
    <field name="arch" type="xml">
        <!-- Add after a field -->
        <xpath expr="//field[@name='existing_field']" position="after">
            <field name="new_field"/>
        </xpath>
        <!-- Replace an element -->
        <xpath expr="//button[@name='old_action']" position="replace">
            <button name="new_action" type="object" string="New"/>
        </xpath>
        <!-- Add inside a group -->
        <xpath expr="//group[@name='group_name']" position="inside">
            <field name="another_field"/>
        </xpath>
    </field>
</record>
```

### Action & Menu

```xml
<record id="module_model_action" model="ir.actions.act_window">
    <field name="name">Models</field>
    <field name="res_model">module.model</field>
    <field name="view_mode">tree,form</field>
</record>

<menuitem id="module_menu_root" name="Module" sequence="10"/>
<menuitem id="module_menu_model" name="Models"
          parent="module_menu_root"
          action="module_model_action" sequence="10"/>
```

## Security

### `ir.model.access.csv`

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_module_model_user,module.model.user,model_module_model,base.group_user,1,1,1,0
access_module_model_manager,module.model.manager,model_module_model,module.group_manager,1,1,1,1
```

**Note:** Model ID uses `model_` prefix + model `_name` with dots replaced by underscores: `module.model` -> `model_module_model`

### Record Rules

```xml
<record id="module_model_rule_company" model="ir.rule">
    <field name="name">Module Model: Multi-company</field>
    <field name="model_id" ref="model_module_model"/>
    <field name="domain_force">[('company_id', 'in', company_ids)]</field>
</record>
```

### `noupdate` Usage

- `noupdate="1"` — Data users may customize (email templates, default records). Module updates won't overwrite.
- Omit `noupdate` — Data that must always match the module (security rules, views).

## Website / eCommerce

### Asset Registration

**Two approaches — both valid in Odoo 17:**

1. **Manifest approach** (preferred for simple cases):
```python
# In __manifest__.py
'assets': {
    'web.assets_frontend': [
        '/module_name/static/src/scss/theme.scss',
        '/module_name/static/src/js/main.js',
    ],
},
```

2. **XML approach** (for conditional/complex loading):
```xml
<!-- data/ir_asset.xml -->
<record id="asset_theme_scss" model="ir.asset">
    <field name="name">Module: Theme SCSS</field>
    <field name="bundle">web.assets_frontend</field>
    <field name="path">/module_name/static/src/scss/theme.scss</field>
</record>
```

### QWeb Page Template

```xml
<template id="page_custom" name="Custom Page">
    <t t-call="website.layout">
        <div id="wrap" class="oe_structure">
            <section class="s_custom_section">
                <div class="container">
                    <h1>Page Title</h1>
                </div>
            </section>
        </div>
    </t>
</template>
```

### RTL Support

```scss
// Use logical properties for RTL compatibility
.element {
    margin-inline-start: 1rem;  // instead of margin-left
    padding-inline-end: 1rem;   // instead of padding-right
}

// Or explicit RTL overrides
html[dir="rtl"] .element {
    text-align: right;
}
```

## Migration

### Version Migration Scripts

Located at `migrations/<version>/pre-migrate.py` or `post-migrate.py`:

```python
def migrate(cr, version):
    """Pre-migration: runs before module update."""
    cr.execute("ALTER TABLE module_model ADD COLUMN IF NOT EXISTS new_field VARCHAR")
```

### Manifest Hooks

```python
# In __manifest__.py
'pre_init_hook': 'pre_init_hook',
'post_init_hook': 'post_init_hook',
'uninstall_hook': 'uninstall_hook',
```

```python
# In __init__.py (top-level)
def post_init_hook(env):
    """Runs after module install."""
    env['module.model'].search([]).write({'active': True})
```

## Testing

```python
from odoo.tests.common import TransactionCase, tagged

@tagged('post_install', '-at_install')
class TestModuleModel(TransactionCase):

    def setUp(self):
        super().setUp()
        self.model = self.env['module.model'].create({
            'name': 'Test Record',
        })

    def test_create(self):
        self.assertEqual(self.model.name, 'Test Record')
        self.assertEqual(self.model.state, 'draft')

    def test_confirm(self):
        self.model.action_confirm()
        self.assertEqual(self.model.state, 'confirmed')
```

Run tests: `docker compose exec odoo odoo -d tapme --test-enable --test-tags /module_name --stop-after-init`

## Docker Dev Workflow

| Change Type | Action |
|-------------|--------|
| XML/QWeb | Auto-reloaded (dev mode) |
| Python | `docker compose restart odoo` |
| Update module | `docker compose exec odoo odoo -u module_name -d tapme --stop-after-init` |
| Odoo shell | `docker compose exec odoo odoo shell -d tapme` |
| Install module | `docker compose exec odoo odoo -i module_name -d tapme --stop-after-init` |

## Enforced Rules

1. **`__init__.py` chain** — Every package directory (`models/`, `controllers/`, `wizards/`) must have `__init__.py` importing its modules. Top-level `__init__.py` must import those packages. Missing imports = module silently broken.
2. **Security first** — Always create `security/ir.model.access.csv` when adding models. No access CSV = nobody can use the model.
3. **Manifest sync** — Always add new data/view files to `__manifest__.py` `data` list. New SCSS/JS to `assets`. Forgotten files = silently ignored.
4. **`_description` on every model** — Required by Odoo. Missing = log warnings and broken admin UI.
5. **XML ID convention** — `module_name.object_type_name` (e.g., `mymodule.model_view_form`).
6. **Version format** — Use `17.0.x.y.z` in `__manifest__.py`.
7. **No silent `sudo()`** — Never use `sudo()` without a comment explaining why elevated privileges are needed.

## Red Flags

- Model without `_description`
- Missing `__init__.py` in a package directory
- New model without `ir.model.access.csv` entry
- File created but not added to `__manifest__.py`
- `sudo()` without justification comment
- Hardcoded XML IDs without module prefix
- `noupdate="1"` on security rules or views
