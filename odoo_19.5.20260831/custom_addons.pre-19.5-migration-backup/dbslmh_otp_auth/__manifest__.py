{
    'name': 'Secure 2FA: SMS & Email Login with OTP',
    'summary': 'Universal Two-Factor Authentication via SMS & Email (Login, Signup, Portal)',
    'description': """
Secure Mobile & Email OTP 2FA
=============================

A comprehensive security solution for Odoo that enables robust Two-Factor Authentication (2FA) via both SMS and Email.
Designed for flexibility and user convenience, this module secures your portal and backend access without compromising the user experience.

🌟 Key Features:
================

📱 Dual-Channel Authentication:
• SMS & Email OTP support
• Intelligent routing based on user login method

🔒 Robust Security:
• Enforced 2FA for Internal and Portal users
• Global and User-level configuration
• Configurable OTP validity periods

⚡ Seamless Experience:
• Native Odoo UI integration
• Fast delivery via Odoo's SMS/Email gateways
• Auto-detection of new signups (Dual Delivery)

Developed by: Dot BD Solutions Limited
Lead Developer: Rafiur Rahman Rafit
    """,
    'author': "Dot BD Solutions Limited",
    'company': "Dot BD Solutions Limited",
    'website': "https://www.dotbdsolutions.com",
    'category': 'Website/Authentication',
    'version': '19.0.1.0.0',
    'sequence': 1,
    'license': 'OPL-1',
    'application': True,
    'installable': True,
    'auto_install': False,

    'depends': ['base', 'web', 'portal', 'mail', 'sms', 'auth_totp', 'auth_totp_mail', 'auth_signup'],
    
    'data': [
        'security/ir.model.access.csv',
        'data/mail_template_data.xml',
        'views/res_users_views.xml',
        'views/res_config_settings_views.xml',
        'views/totp_templates.xml',
        'views/portal_templates.xml',
        'views/signup_templates.xml',
    ],
    
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/dotbd_solutions_logo.png',
        'static/description/screenshot/banner.png',
        # 'static/description/screenshot/main_screenshot.png',
        'static/description/screenshot/setup_settings.png',
        'static/description/screenshot/create_intern_user.png',
        'static/description/screenshot/create_portal_user.png',
        'static/description/screenshot/reset_password.png',
        'static/description/screenshot/grant_portal_access.png',
        'static/description/screenshot/global_settings.png',
        'static/description/screenshot/website_signup_form.png',
        'static/description/screenshot/user_otp_enabled.png',
        'static/description/screenshot/email_otp_screen.png',
    ],
    
    # Additional metadata
    'keywords': [
        'otp', '2fa', 'authentication', 'security', 'sms', 'email', 'login', 'signup', 
        'portal', 'two-factor', 'verification', 'mobile login', 'secure access', 
        'passwordless', 'protection', 'odoo security', 'access control'
    ],
    
    # Commercial
    'price': 15.99,
    'currency': 'USD',
    'support': 'info@dotbdsolutions.com',
    'maintainer': 'Dot BD Solutions Limited',
}
