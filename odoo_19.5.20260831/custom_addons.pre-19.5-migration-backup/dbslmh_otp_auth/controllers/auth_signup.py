from odoo import http, _
from odoo.addons.auth_signup.controllers.main import AuthSignupHome
from odoo.addons.web.controllers.home import SIGN_UP_REQUEST_PARAMS
from odoo.http import request

SIGN_UP_REQUEST_PARAMS.add('phone')

class AuthSignupHomeMobile(AuthSignupHome):

    @http.route('/web/signup', type='http', auth='public', website=True, sitemap=False)
    def web_auth_signup(self, *args, **kw):
        return super(AuthSignupHomeMobile, self).web_auth_signup(*args, **kw)

    def _prepare_signup_values(self, qcontext):
        values = super(AuthSignupHomeMobile, self)._prepare_signup_values(qcontext)
        if qcontext.get('phone'):
            values['phone'] = qcontext.get('phone')
        return values
