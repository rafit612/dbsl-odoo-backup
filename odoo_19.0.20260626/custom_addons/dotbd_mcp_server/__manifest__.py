{
    'name': 'MCP Server for Odoo Community',
    'version': '19.0.1.1.0',
    'category': 'Productivity',
    'summary': 'Connect Claude, ChatGPT, Cursor and other AI clients to Odoo with strict, audited access',
    'description': """
Turns Odoo into a remote Model Context Protocol server, inside Odoo, with no extra process.
Every action runs as the connected Odoo user, on the models and fields an administrator allows.
    """,
    'author': 'DBSL',
    'website': 'https://www.dbsl.com.bd',
    'license': 'OPL-1',
    'depends': ['base', 'base_setup', 'web', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/rules.xml',
        'data/cron.xml',
        'views/mcp_model_views.xml',
        'views/mcp_custom_tool_views.xml',
        'views/mcp_log_views.xml',
        'views/mcp_oauth_views.xml',
        'views/res_config_settings_views.xml',
        'views/res_users_views.xml',
        'views/oauth_templates.xml',
        'wizards/mcp_setup_wizard_views.xml',
        'wizards/mcp_connection_test_views.xml',
        'wizards/mcp_tool_tester_views.xml',
        'views/menus.xml',
    ],
    'images': ['static/description/icon.png'],
    'installable': True,
    'application': True,
}
