# -*- coding: utf-8 -*-
"""Structural guarantees. These fail the build rather than leaving a hole."""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestKormiSecurityInvariants(TransactionCase):

    def test_no_kormi_group_implies_internal_user(self):
        """The single most important invariant in the module.

        A Kormi group that implies base.group_user would silently convert every
        portal user granted it into a billable internal user, which is exactly
        what this module exists to avoid.
        """
        internal = self.env.ref('base.group_user')
        for xmlid in ('dotbd_kormi_hr.group_kormi_officer',
                      'dotbd_kormi_hr.group_kormi_admin'):
            group = self.env.ref(xmlid)
            implied = group.all_implied_ids if hasattr(group, 'all_implied_ids') \
                else group.implied_ids
            self.assertNotIn(
                internal, implied,
                '%s implies base.group_user. A portal user given this group '
                'becomes an internal user and consumes a licence.' % xmlid)

    def test_every_portal_route_enforces_a_grant(self):
        """No /portal/ endpoint may skip @requires_grant.

        Walks the live routing map, so a new endpoint added without the
        decorator fails here instead of shipping unguarded.
        """
        unguarded = []
        for rule in self.env['ir.http'].routing_map().iter_rules():
            endpoint = rule.endpoint
            routes = endpoint.routing.get('routes') or []
            if not any('/kormi/api/v1/portal/' in r for r in routes):
                continue
            func = getattr(endpoint, 'original_endpoint', None) or endpoint.func
            if not hasattr(func, '_kormi_requires_grant'):
                unguarded.append(routes)
        self.assertFalse(
            unguarded,
            'These portal routes are missing @requires_grant: %s' % unguarded)

    # auth='public' is the module's entire anonymous attack surface, so it is
    # an exact allowlist rather than a count: adding a fourth entry has to be a
    # deliberate edit to this list, with a reason written next to it.
    #
    #   /info          — version probe. Reveals only the Odoo version, which
    #                    /web/login already leaks, and lets the app tell
    #                    "wrong URL" from "module not installed" before asking
    #                    anyone for a credential.
    #   /auth/session  — token → session. Cannot require auth; the token IS the
    #                    credential being presented.
    #   /auth/login    — password → session + token. Cannot require auth for the
    #                    same reason. Shares /auth/session's throttle.
    #
    # Both credential routes are rate-limited per IP and log every failure.
    PUBLIC_ROUTES = [
        '/kormi/api/v1/auth/login',
        '/kormi/api/v1/auth/session',
        # A photo next to a name: images load with a plain GET that carries no
        # session. Serves only an avatar, only with an HMAC signature the
        # server hands out to users who may already see that person
        # (controllers/avatar.py); a wrong signature is a 404.
        '/kormi/api/v1/avatar/<string:kind>/<int:record_id>/<string:token>',
        '/kormi/api/v1/info',
    ]

    def test_public_routes_are_exactly_the_allowlist(self):
        """auth='public' is the attack surface. Nothing joins it by accident."""
        public = []
        for rule in self.env['ir.http'].routing_map().iter_rules():
            routing = rule.endpoint.routing
            routes = routing.get('routes') or []
            if not any(r.startswith('/kormi/api/') for r in routes):
                continue
            if routing.get('auth') == 'public':
                public.extend(routes)
        self.assertEqual(
            sorted(set(public)), self.PUBLIC_ROUTES,
            'Anonymous routes under /kormi/api changed. If this is intended, '
            'add it to PUBLIC_ROUTES with a comment saying why it cannot '
            'require authentication. Found: %s' % sorted(set(public)))

    def test_audit_log_is_append_only(self):
        entry = self.env['kormi.audit.log']._record('test.action', note='x')
        self.assertTrue(entry, 'audit row should have been created')
        with self.assertRaises(Exception):
            entry.write({'note': 'tampered'})
        with self.assertRaises(Exception):
            entry.unlink()
