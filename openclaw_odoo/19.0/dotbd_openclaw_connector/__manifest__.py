{
    'name': 'OpenClaw Connector',
    'version': '19.0.1.2.0',
    'category': 'Productivity',
    'summary': 'Connect your OpenClaw bot to Odoo through MCP: access token, '
               'access rules, approvals and audit',
    'description': """
OpenClaw Connector
==================
Lets an OpenClaw agent work with Odoo through the Model Context Protocol (MCP).

* One access token per connection, with an expiry date, locked to the first
  client that uses it; optional allowed IPs and allowed domains
* Every call runs as the Odoo user you choose: Odoo access rights, record rules
  and companies apply as in the normal interface
* Extra restriction layer: read-only / read and write / full mode, allowed models,
  hidden and read-only fields, extra domains, record limits, allowed buttons
* Human approval for deletes, bulk changes and chosen buttons
* Full audit log of every call
* On connect, OpenClaw is told exactly what it may do: user, groups, mode and
  the read / create / write / delete rights per model
* Setup guide inside the module
""",
    'author': 'Dot BD Solutions Limited, Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'mail'],
    'data': [
        'security/openclaw_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'wizard/openclaw_token_wizard_views.xml',
        'views/openclaw_connection_views.xml',
        'views/openclaw_model_rule_views.xml',
        'views/openclaw_approval_views.xml',
        'views/openclaw_audit_views.xml',
        'views/openclaw_guide_views.xml',
        'views/res_config_settings_views.xml',
        'views/openclaw_menus.xml',
    ],
    'installable': True,
    'application': True,
}
