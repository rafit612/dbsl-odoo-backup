#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit

import werkzeug.exceptions

from odoo import models
from odoo.http import request, Response


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _pre_dispatch(cls, rule, args):
        # Run parent: handles OPTIONS abort for routes with cors= set,
        # applies per-route cors headers to future_response, etc.
        try:
            super()._pre_dispatch(rule, args)
        except werkzeug.exceptions.HTTPException:
            # Parent already handled this request (e.g. OPTIONS on a cors= route).
            raise

        # Routes that already have cors= are fully handled by the parent.
        if rule.endpoint.routing.get('cors'):
            return

        # Lazy import to avoid circular-import issues at module load time.
        from ..controllers.cors import (
            _make_cors_headers,
            CORS_ALLOW_HEADERS,
            CORS_MAX_AGE,
        )

        origin = request.httprequest.headers.get('Origin', '')

        # ── OPTIONS preflight for routes without cors= ──────────────────────
        if request.httprequest.method == 'OPTIONS':
            cors_headers = _make_cors_headers(origin)
            if cors_headers:
                resp = Response(status=204)
                for name, value in cors_headers:
                    resp.headers[name] = value
                resp.headers['Access-Control-Allow-Headers'] = CORS_ALLOW_HEADERS
                resp.headers['Access-Control-Max-Age'] = CORS_MAX_AGE
                werkzeug.exceptions.abort(resp)
            # Origin not allowed — let Odoo return its default response
            return

        # ── Normal request: inject CORS headers via future_response ─────────
        # Dispatcher.post_dispatch → _inject_future_response adds these to
        # the actual response before it is sent to the client.
        for name, value in _make_cors_headers(origin):
            request.future_response.headers.set(name, value)
