# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class DocumentCentralizeRule(models.Model):
    """Community replacement for the Enterprise documents_* bridge modules:
    attachments of a given model are automatically filed as documents in a
    target folder (Files Centralization)."""
    _name = 'document.centralize.rule'
    _description = 'Files Centralization Rule'

    name = fields.Char(required=True)
    model_name = fields.Char(
        string='Model', required=True,
        help="Technical model name, e.g. hr.applicant, project.task, "
             "account.move, fleet.vehicle, product.template.")
    folder_id = fields.Many2one(
        'document.document', string='Folder', required=True,
        domain=[('type', '=', 'folder')], ondelete='cascade')
    tag_ids = fields.Many2many('document.tag', string='Tags')
    company_id = fields.Many2one('res.company', string='Company')
    active = fields.Boolean(default=True)
    is_model_installed = fields.Boolean(
        compute='_compute_is_model_installed', string='Model Installed')

    _sql_constraints = [
        ('model_uniq', 'unique (model_name, company_id)',
         'A centralization rule already exists for this model.'),
    ]

    @api.depends('model_name')
    def _compute_is_model_installed(self):
        for rule in self:
            rule.is_model_installed = rule.model_name in self.env

    @api.model
    def _get_rule_for_model(self, model_name):
        if not model_name or model_name not in self.env:
            return self.browse()
        return self.search([('model_name', '=', model_name)], limit=1)

    def _create_document_for_attachment(self, attachment):
        """Create the document record filing `attachment` in the rule's
        folder. The attachment stays linked to its original record so the
        business flow (invoice, applicant CV, ...) keeps working."""
        self.ensure_one()
        record_name = ''
        if attachment.res_id and attachment.res_model in self.env:
            record = self.env[attachment.res_model].sudo().browse(
                attachment.res_id).exists()
            record_name = record.display_name if record else ''
        return self.env['document.document'].sudo().create({
            'name': attachment.name or record_name or _('Document'),
            'type': 'binary',
            'file_name': attachment.name,
            'attachment_id': attachment.id,
            'folder_id': self.folder_id.id,
            'tag_ids': [(6, 0, self.tag_ids.ids)],
            'company_id': (self.company_id.id
                           or attachment.company_id.id or False),
            'owner_id': False,
        })

    SKIP_MODEL_PREFIXES = ('ir.', 'mail.', 'bus.', 'base.', 'res.config',
                           'web_editor.', 'spreadsheet.', 'discuss.')

    def action_auto_configure(self):
        """One-click setup: create a folder + rule for every installed model
        that already has attachments (Sales, CRM, Purchase, Projects, ...),
        then import all their existing files."""
        self.env.cr.execute("""
            SELECT res_model
              FROM ir_attachment
             WHERE res_model IS NOT NULL
               AND res_id IS NOT NULL AND res_id != 0
               AND res_field IS NULL
               AND type = 'binary'
             GROUP BY res_model
        """)
        model_names = [row[0] for row in self.env.cr.fetchall()]
        Document = self.env['document.document'].sudo()
        apps_root = Document.search([
            ('name', '=', 'Apps'), ('type', '=', 'folder'),
            ('folder_id', '=', False)], limit=1)
        if not apps_root:
            apps_root = Document.create({
                'name': 'Apps', 'type': 'folder', 'owner_id': False})
        for model_name in model_names:
            if (model_name == 'document.document'
                    or model_name.startswith(self.SKIP_MODEL_PREFIXES)
                    or model_name not in self.env
                    or self.env[model_name].is_transient()):
                continue
            if self.with_context(active_test=False).search_count(
                    [('model_name', '=', model_name)]):
                continue
            description = (self.env['ir.model']._get(model_name).name
                           or model_name)
            folder = Document.search([
                ('name', '=', description),
                ('folder_id', '=', apps_root.id)], limit=1)
            if not folder:
                folder = Document.create({
                    'name': description, 'type': 'folder',
                    'folder_id': apps_root.id, 'owner_id': False})
            self.create({
                'name': description,
                'model_name': model_name,
                'folder_id': folder.id,
            })
        # import existing files for every active rule (presets included)
        return self.search([]).action_sync_existing()

    def action_sync_existing(self):
        """Import the attachments that already exist on the rule's model
        (like enabling centralization in Enterprise)."""
        created = 0
        Document = self.env['document.document'].sudo()
        for rule in self:
            if rule.model_name not in self.env:
                continue
            attachments = self.env['ir.attachment'].sudo().search([
                ('res_model', '=', rule.model_name),
                ('res_id', '!=', 0),
                ('res_field', '=', False),
                ('type', '=', 'binary'),
            ])
            existing = Document.with_context(active_test=False).search([
                ('attachment_id', 'in', attachments.ids)])
            for attachment in attachments - existing.attachment_id:
                rule._create_document_for_attachment(attachment)
                created += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _('%s document(s) imported.', created),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
