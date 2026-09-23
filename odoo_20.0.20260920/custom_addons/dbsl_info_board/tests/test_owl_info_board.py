# -*- coding: utf-8 -*-
"""Browser tests for the OWL dashboards.

The OWL 3 migration (Odoo 20.1) rewrote every widget in this module:
useService -> usePlugin, useState -> proxy, t-esc -> t-out, and template
expressions now need an explicit `this.`. None of that is visible to a module
install — a broken component only shows up when the client renders it. These
tests open each dashboard in a real browser and fail on any console error.
"""

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestOwlInfoBoard(HttpCase):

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

    def test_info_board_renders(self):
        """The info board and all its widgets render without console errors."""
        self._open_client_action('dbsl_info_board.action_open_info_board',
                                 '.dbsl-info-board')

    def test_islamic_services_renders(self):
        """The Islamic services page renders without console errors."""
        self._open_client_action('dbsl_info_board.action_islamic_services',
                                 '.dbsl-islamic-services-container')

    def test_component_base_still_provides_env_and_props(self):
        """Our components read this.env / this.props, which OWL 3 dropped.

        Odoo keeps them alive: web/static/src/owl2/owl3_compatibility_layer.js
        does `owl.Component = Component`, a subclass whose constructor sets
        this.props = useProps() and this.env = useEnv(). Core relies on it in
        hundreds of files. Our click handlers (e.g. the info board's
        onSaveAnnouncement) only work because of it, and a render test would
        not notice if it went away — so assert it directly. If this fails,
        those components need useProps()/usePlugin instead.
        """
        self.browser_js(
            '/odoo',
            """
            const { Component } = odoo.loader.modules.get('@odoo/owl');
            const src = Component.toString();
            console.log(/useProps|useEnv/.test(src)
                ? 'test successful'
                : 'error: @odoo/owl Component is the plain OWL 3 one, '
                  + 'this.env and this.props are undefined in our components');
            """,
            'odoo.isReady === true',
            login='admin',
            timeout=120,
        )
