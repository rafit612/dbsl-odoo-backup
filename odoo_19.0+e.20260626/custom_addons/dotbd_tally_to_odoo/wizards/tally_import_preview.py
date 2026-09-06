from odoo import fields, models


class TallyImportPreviewLine(models.TransientModel):
    """One row of the dry-run preview: exactly what the import would do to one
    record, decided by the same matching rules the import itself uses, but
    without writing anything."""

    _name = "tally.import.preview.line"
    _description = "Tally Accounting to Odoo - Preview Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one(
        "tally.import.wizard", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    stage = fields.Char("Stage", readonly=True)
    model_label = fields.Char("Record Type", readonly=True)
    name = fields.Char("Record", readonly=True)
    detail = fields.Char("Details", readonly=True)
    operation = fields.Selection(
        [("create", "Create"),
         ("update", "Update"),
         ("skip", "Unchanged"),
         ("warn", "Warning")],
        "Action", readonly=True)
