# -*- coding: utf-8 -*-

from . import mutho_sms_service
from . import sms_send_wizard
from . import sms_api_override

# Optional CRM integration - only load if CRM module is installed
# This prevents errors when CRM is not installed
try:
    from odoo.addons import crm
    from . import crm_sms_integration
except (ImportError, ModuleNotFoundError):
    pass