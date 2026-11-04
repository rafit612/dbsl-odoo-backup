import time

from psycopg2.extensions import ISOLATION_LEVEL_READ_COMMITTED

from odoo import api, fields, models
from odoo.modules import module as odoo_module

WINDOW_SECONDS = 60


class McpRate(models.Model):
    """Per-minute request counters in the database, so the limit holds across workers."""
    _name = 'dotbd.mcp.rate'
    _description = 'MCP Rate Counter'

    bucket = fields.Char(required=True, index=True)
    slot = fields.Integer(required=True, index=True)
    hits = fields.Integer(default=0)

    _bucket_slot_uniq = models.Constraint('unique(bucket, slot)', 'One counter per bucket and minute.')

    @api.model
    def _hit(self, bucket):
        """Count one hit and return the new total for this minute.

        Uses its own short transaction: holding the row lock until a slow tool finished would
        make a user's parallel requests queue behind each other.
        """
        query = """
            INSERT INTO dotbd_mcp_rate (bucket, slot, hits, create_date, write_date)
            VALUES (%s, %s, 1, now() at time zone 'UTC', now() at time zone 'UTC')
            ON CONFLICT (bucket, slot) DO UPDATE SET hits = dotbd_mcp_rate.hits + 1
            RETURNING hits
        """
        args = (bucket, self._slot())
        if odoo_module.current_test:
            self.env.cr.execute(query, args)
            return self.env.cr.fetchone()[0]
        with self.env.registry.cursor() as cr:
            # Odoo cursors are REPEATABLE READ, where parallel updates of one row abort and retry the whole
            # request. READ COMMITTED makes them wait their turn, which is all a counter needs.
            cr.connection.set_isolation_level(ISOLATION_LEVEL_READ_COMMITTED)
            cr.execute(query, args)
            return cr.fetchone()[0]

    @api.model
    def _hits(self, bucket):
        self.env.cr.execute('SELECT hits FROM dotbd_mcp_rate WHERE bucket = %s AND slot = %s', (bucket, self._slot()))
        row = self.env.cr.fetchone()
        return row[0] if row else 0

    @api.model
    def _slot(self):
        return int(time.time() // WINDOW_SECONDS)

    @api.model
    def _retry_after(self):
        return WINDOW_SECONDS - int(time.time() % WINDOW_SECONDS)

    @api.model
    def _cleanup(self):
        self.env.cr.execute('DELETE FROM dotbd_mcp_rate WHERE slot < %s', (self._slot() - 5,))
