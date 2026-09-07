# -*- coding: utf-8 -*-
import logging

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.modules.module import get_manifest
from odoo.tools.convert import convert_file

_logger = logging.getLogger(__name__)

MODULE = 'dotbd_hotel_management'
# A record that only ever exists once the module's demo data has actually
# loaded -- checking for it is what lets this wizard refuse to run twice
# instead of silently re-processing files that would just no-op record by
# record (harmless, since XML load-by-xmlid is itself idempotent, but slow
# and confusing to click through with no explanation).
MARKER_XMLID = f'{MODULE}.demo_property'


class HotelDemoDataWizard(models.TransientModel):
    """Loads this module's demo data into a database that does not have it.

    A fresh database only gets a module's demo data if "Load demonstration
    data" was ticked when the database was *created* -- installing the
    module afterwards on a database that opted out never retrofits it, and
    there is no built-in Odoo screen to do that later for one module on its
    own. This wizard runs the exact same loader Odoo's own installer calls
    for demo files (``odoo.tools.convert.convert_file``, in demo mode), by
    hand, against the current database, so a developer who skipped demo
    data at setup time is not stuck recreating the whole database to see
    the module populated.
    """

    _name = 'hotel.demo.data.wizard'
    _description = 'Load Hotel Demo Data'

    already_loaded = fields.Boolean(
        compute='_compute_already_loaded',
        help="Whether this module's demo data appears to be loaded already.",
    )

    def _compute_already_loaded(self):
        marker = self.env.ref(MARKER_XMLID, raise_if_not_found=False)
        for wizard in self:
            wizard.already_loaded = bool(marker)

    def action_load_demo_data(self):
        self.ensure_one()
        if self.env.ref(MARKER_XMLID, raise_if_not_found=False):
            raise UserError(self.env._(
                "This module's demo data is already loaded in this "
                "database. There is nothing left to load."
            ))

        manifest = get_manifest(MODULE)
        demo_files = manifest.get('demo') or []
        if not demo_files:
            raise UserError(self.env._(
                "This module does not ship any demo data."
            ))

        # Superuser + install_demo=True, matching exactly how Odoo's own
        # loader runs demo files at install time (odoo/modules/loading.py) --
        # demo records routinely need to bypass ordinary access rules (they
        # write across every department in one pass) the same way a fresh
        # install's demo phase does.
        env = self.env(su=True, context=dict(self.env.context, install_demo=True))
        idref = {}
        loaded = []
        with env.cr.savepoint():
            # A database installed without demo data already got this
            # module's own starter property (see
            # hotel.property._ensure_bootstrap_property). Left in place,
            # it would sit empty next to the demo property this wizard is
            # about to add -- indistinguishable, from the dashboard, from
            # demo data having failed to load.
            env['hotel.property']._unlink_unused_bootstrap_properties()
            for filename in demo_files:
                _logger.info("Loading demo file %s/%s", MODULE, filename)
                convert_file(env, MODULE, filename, idref, mode='init', noupdate=True)
                env.cr.flush()
                loaded.append(filename)

        _logger.info("Hotel demo data wizard: loaded %s", ", ".join(loaded))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._("Demo data loaded"),
                'message': self.env._(
                    "%(count)s demo data file(s) loaded: sample property, "
                    "rooms, guests, bookings, spa/activity records and POS "
                    "history. Refresh any open list to see them.",
                    count=len(loaded),
                ),
                'type': 'success',
                'sticky': True,
            },
        }
