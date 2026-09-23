# -*- coding: utf-8 -*-
"""Browser tests for the OWL dashboards.

The OWL 3 migration (Odoo 20.1) rewrote every component in this module:
useService -> usePlugin, useState -> proxy, t-esc -> t-out, and template
expressions now need an explicit `this.`. None of that is visible to a module
install — a broken component only shows up when the client renders it. These
tests open each dashboard in a real browser and fail on any console error.
"""

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestOwlDashboards(HttpCase):

    def _open_client_action(self, tag, marker):
        """Open a client action and wait until its root element is in the DOM."""
        self.browser_js(
            '/odoo',
            f"""
            (async () => {{
                await odoo.__WOWL_DEBUG__?.root?.actionService?.doAction?.(
                    {{ type: 'ir.actions.client', tag: '{tag}' }});
                const found = await new Promise(resolve => {{
                    const deadline = Date.now() + 20000;
                    const tick = () => {{
                        if (document.querySelector('{marker}')) return resolve(true);
                        if (Date.now() > deadline) return resolve(false);
                        setTimeout(tick, 200);
                    }};
                    tick();
                }});
                console.log(found
                    ? 'test successful'
                    : 'error: {tag} did not render {marker}');
            }})();
            """,
            'odoo.isReady === true',
            login='admin',
            timeout=120,
        )

    def test_attendance_dashboard_renders(self):
        """The main attendance dashboard renders without console errors."""
        self._open_client_action('attendance_main_dashboard', '.o_att_greeting')

    def test_payroll_dashboard_renders(self):
        """The payroll dashboard renders without console errors."""
        self._open_client_action('dotbd_payroll_dashboard', '.o_payroll_dashboard')
