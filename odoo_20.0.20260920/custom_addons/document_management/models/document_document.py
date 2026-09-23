# -*- coding: utf-8 -*-
import base64
import io
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import human_size

try:
    import openpyxl
except Exception:  # optional dependency for XLSX creation
    openpyxl = None


class DocumentDocument(models.Model):
    _name = 'document.document'
    _description = 'Document'
    _inherit = ['mail.thread', 'mail.activity.mixin',
                'mail.alias.mixin.optional']
    _order = 'is_folder desc, name'
    _parent_name = 'folder_id'
    _parent_store = True

    name = fields.Char(required=True, tracking=True)
    type = fields.Selection([
        ('binary', 'File'),
        ('url', 'URL'),
        ('folder', 'Folder'),
    ], default='binary', required=True, string='Type')
    is_folder = fields.Boolean(compute='_compute_is_folder', store=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(string='Color')

    # File content (stored on a dedicated ir.attachment, like Enterprise)
    attachment_id = fields.Many2one('ir.attachment', string='Attachment',
                                    ondelete='cascade', copy=False)
    datas = fields.Binary(string='File Content', compute='_compute_datas',
                          inverse='_inverse_datas', prefetch=False)
    file_name = fields.Char(string='File Name')
    file_size = fields.Integer(related='attachment_id.file_size', store=True)
    file_size_display = fields.Char(string='Size',
                                    compute='_compute_file_size_display')
    mimetype = fields.Char(related='attachment_id.mimetype', store=True)
    preview_type = fields.Selection([
        ('folder', 'Folder'),
        ('url', 'URL'),
        ('image', 'Image'),
        ('pdf', 'PDF'),
        ('text', 'Text'),
        ('audio', 'Audio'),
        ('video', 'Video'),
        ('spreadsheet', 'Spreadsheet'),
        ('office', 'Office Document'),
        ('file', 'File'),
    ], string='Preview Type', compute='_compute_preview_type', store=True)
    can_preview = fields.Boolean(compute='_compute_preview_type', store=True)
    file_extension = fields.Char(compute='_compute_file_extension', store=True)
    previous_attachment_ids = fields.Many2many(
        'ir.attachment', 'document_attachment_history_rel',
        string='Version History', copy=False)

    # URL type
    url = fields.Char(string='Link URL', size=1024, tracking=True)

    # Organization
    folder_id = fields.Many2one(
        'document.document', string='Folder', ondelete='restrict',
        domain=[('type', '=', 'folder')], index=True, tracking=True)
    parent_path = fields.Char(index=True)
    children_ids = fields.One2many('document.document', 'folder_id',
                                   string='Contents')
    children_count = fields.Integer(compute='_compute_children_count')
    tag_ids = fields.Many2many('document.tag', 'document_tag_rel',
                               string='Tags')

    # Ownership / context
    owner_id = fields.Many2one('res.users', string='Owner',
                               default=lambda self: self.env.user,
                               tracking=True, index=True)
    partner_id = fields.Many2one('res.partner', string='Contact',
                                 tracking=True)
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company,
                                 index=True)

    # Favorites / lock
    favorited_ids = fields.Many2many('res.users', 'document_favorite_user_rel',
                                     string='Favorite of')
    is_favorited = fields.Boolean(compute='_compute_is_favorited',
                                  inverse='_inverse_is_favorited',
                                  string='Favorite')
    lock_uid = fields.Many2one('res.users', string='Locked by', copy=False)
    is_locked = fields.Boolean(compute='_compute_is_locked')

    # Sharing
    access_token = fields.Char(string='Security Token', copy=False,
                               default=lambda self: uuid.uuid4().hex)
    is_shared = fields.Boolean(string='Shared', copy=False, tracking=True)
    share_deadline = fields.Date(string='Share Valid Until')
    share_url = fields.Char(string='Share Link', compute='_compute_share_url')

    # Document request (placeholder document waiting for a file)
    is_request = fields.Boolean(compute='_compute_is_request', store=True,
                                string='Requested Document')
    requestee_partner_id = fields.Many2one('res.partner',
                                           string='Requested From')

    # Full-text search inside file content (attachment_indexation)
    index_content = fields.Text(related='attachment_id.index_content',
                                string='Indexed Content')

    # Access control (like Enterprise documents.access)
    access_internal = fields.Selection([
        ('none', 'No Access'),
        ('view', 'Can View'),
        ('edit', 'Can Edit'),
    ], string='Internal Users', default='edit', required=True, tracking=True,
        help='Default access level for internal users who are neither the '
             'owner nor explicitly invited.')
    access_ids = fields.One2many('document.access', 'document_id',
                                 string='Invited Members', copy=False)
    user_permission = fields.Selection([
        ('none', 'None'),
        ('view', 'Viewer'),
        ('edit', 'Editor'),
    ], compute='_compute_user_permission', string='My Permission')

    # Trash (delayed deletion, like Enterprise)
    deletion_date = fields.Date(
        string='Deletion Date', copy=False,
        help='Date on which this trashed document will be deleted forever.')

    # ------------------------------------------------------------------
    # Compute / inverse
    # ------------------------------------------------------------------
    @api.depends('type')
    def _compute_is_folder(self):
        for document in self:
            document.is_folder = document.type == 'folder'

    @api.depends('attachment_id', 'attachment_id.raw')
    def _compute_datas(self):
        # Odoo 20 removed ir.attachment.datas; raw is bytes, while this
        # field stays a base64 Binary for the form widget.
        for document in self:
            raw = document.attachment_id.raw
            document.datas = base64.b64encode(raw) if raw else False

    def _inverse_datas(self):
        for document in self:
            if document.type != 'binary':
                continue
            if not document.datas:
                document.attachment_id = False
                continue
            if document.attachment_id:
                # keep old version in history
                document.previous_attachment_ids = [
                    (4, document.attachment_id.id)]
            attachment = self.env['ir.attachment'].sudo().create({
                'name': document.file_name or document.name,
                'raw': base64.b64decode(document.datas),
                'res_model': document._name,
                'res_id': document.id,
            })
            document.attachment_id = attachment

    @api.depends('file_size')
    def _compute_file_size_display(self):
        for document in self:
            document.file_size_display = (
                human_size(document.file_size) if document.file_size else False)

    @api.depends('file_name', 'attachment_id.name')
    def _compute_file_extension(self):
        for document in self:
            name = document.file_name or document.attachment_id.name or ''
            document.file_extension = (
                name.rsplit('.', 1)[1].lower() if '.' in name else False)

    @api.depends('type', 'mimetype', 'file_extension', 'url')
    def _compute_preview_type(self):
        spreadsheet_exts = {'csv', 'xls', 'xlsx', 'ods'}
        spreadsheet_preview_exts = {'csv', 'xls', 'xlsx', 'ods'}
        office_exts = {'doc', 'docx', 'ppt', 'pptx', 'odt', 'odp'}
        office_preview_exts = {'docx', 'pptx', 'odt', 'odp'}
        text_exts = {'txt', 'csv', 'xml', 'json', 'html', 'css', 'js', 'py', 'md'}
        for document in self:
            mimetype = document.mimetype or ''
            extension = (document.file_extension or '').lower()
            preview_type = 'file'
            can_preview = False
            if document.type == 'folder':
                preview_type = 'folder'
            elif document.type == 'url':
                preview_type = 'url'
                can_preview = bool(document.url)
            elif mimetype.startswith('image/'):
                preview_type = 'image'
                can_preview = True
            elif mimetype == 'application/pdf' or extension == 'pdf':
                preview_type = 'pdf'
                can_preview = True
            elif mimetype.startswith('video/'):
                preview_type = 'video'
                can_preview = True
            elif mimetype.startswith('audio/'):
                preview_type = 'audio'
                can_preview = True
            elif extension in spreadsheet_exts:
                preview_type = 'spreadsheet'
                can_preview = extension in spreadsheet_preview_exts
            elif extension in office_exts:
                preview_type = 'office'
                can_preview = extension in office_preview_exts
            elif mimetype.startswith('text/') or extension in text_exts:
                preview_type = 'text'
                can_preview = True
            document.preview_type = preview_type
            document.can_preview = can_preview

    def _compute_children_count(self):
        groups = self.env['document.document']._read_group(
            [('folder_id', 'in', self.ids)], ['folder_id'], ['__count'])
        counts = {folder.id: count for folder, count in groups}
        for document in self:
            document.children_count = counts.get(document.id, 0)

    @api.depends_context('uid')
    @api.depends('favorited_ids')
    def _compute_is_favorited(self):
        for document in self:
            document.is_favorited = self.env.user in document.favorited_ids

    def _inverse_is_favorited(self):
        for document in self:
            if document.is_favorited:
                document.favorited_ids = [(4, self.env.uid)]
            else:
                document.favorited_ids = [(3, self.env.uid)]

    @api.depends_context('uid')
    @api.depends('lock_uid')
    def _compute_is_locked(self):
        for document in self:
            document.is_locked = bool(
                document.lock_uid and document.lock_uid != self.env.user)

    @api.depends('is_shared', 'access_token')
    def _compute_share_url(self):
        base_url = self.get_base_url()
        for document in self:
            if document.is_shared and document.id:
                document.share_url = (
                    f'{base_url}/document/share/{document.id}/'
                    f'{document.access_token}')
            else:
                document.share_url = False

    @api.depends('type', 'attachment_id', 'requestee_partner_id')
    def _compute_is_request(self):
        for document in self:
            document.is_request = (
                document.type == 'binary'
                and not document.attachment_id
                and bool(document.requestee_partner_id))

    @api.depends_context('uid')
    @api.depends('owner_id', 'access_internal', 'access_ids.role')
    def _compute_user_permission(self):
        user = self.env.user
        is_manager = user.has_group(
            'document_management.group_document_manager')
        for document in self:
            if is_manager or document.owner_id == user or not document.id:
                document.user_permission = 'edit'
                continue
            grant = document.access_ids.filtered(
                lambda a: a.partner_id == user.partner_id)
            if grant:
                document.user_permission = grant[0].role
            else:
                document.user_permission = document.access_internal

    # ------------------------------------------------------------------
    # Constraints / ORM
    # ------------------------------------------------------------------
    @api.constrains('folder_id')
    def _check_folder_recursion(self):
        if self._has_cycle('folder_id'):
            raise ValidationError(
                _('You cannot place a folder inside itself.'))

    @api.model_create_multi
    def create(self, vals_list):
        # inherit access settings from the parent folder (Enterprise concept:
        # documents follow their folder's access unless set explicitly)
        for vals in vals_list:
            if vals.get('folder_id') and 'access_internal' not in vals:
                folder = self.browse(vals['folder_id']).exists()
                if folder:
                    vals['access_internal'] = folder.access_internal
                    if folder.access_ids and 'access_ids' not in vals:
                        vals['access_ids'] = [
                            (0, 0, {'partner_id': access.partner_id.id,
                                    'role': access.role})
                            for access in folder.access_ids]
        return super().create(vals_list)

    def write(self, vals):
        restricted = set(vals) - {'favorited_ids', 'is_favorited'}
        if restricted:
            for document in self:
                if document.lock_uid and document.lock_uid != self.env.user \
                        and not self.env.user.has_group(
                            'document_management.group_document_manager'):
                    raise UserError(_(
                        'Document "%(name)s" is locked by %(user)s.',
                        name=document.name, user=document.lock_uid.name))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_non_empty_folder(self):
        for document in self:
            if document.type == 'folder' and document.children_ids:
                raise UserError(_(
                    'Folder "%s" is not empty. Move or delete its contents '
                    'first.', document.name))

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        for document, vals in zip(self, vals_list):
            if 'name' not in (default or {}):
                vals['name'] = _('%s (copy)', document.name)
            vals['access_token'] = uuid.uuid4().hex
        return vals_list

    # ------------------------------------------------------------------
    # Search panel
    # ------------------------------------------------------------------
    @api.model
    def search_panel_select_range(self, field_name, **kwargs):
        # The folder_id comodel is document.document itself: without this
        # override the search panel would list every document (files, links)
        # as a "folder". Restrict it to real folders and always show the full
        # tree, even empty folders.
        if field_name == 'folder_id':
            kwargs['comodel_domain'] = (
                [('type', '=', 'folder')]
                + list(kwargs.get('comodel_domain') or []))
            kwargs['expand'] = True
        return super().search_panel_select_range(field_name, **kwargs)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'document.document',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_open(self):
        """Open a folder (drill down) or preview/download a document."""
        self.ensure_one()
        if self.type == 'folder':
            action = self.env['ir.actions.act_window']._for_xml_id(
                'document_management.action_document_document')
            action['domain'] = [('folder_id', '=', self.id)]
            action['context'] = {
                'default_folder_id': self.id,
                'searchpanel_default_folder_id': self.id,
            }
            action['display_name'] = self.name
            return action
        if self.type == 'url':
            if not self.url:
                raise UserError(_('No URL set on this document.'))
            return {'type': 'ir.actions.act_url', 'url': self.url,
                    'target': 'new'}
        return self.action_download()

    def action_download(self):
        self.ensure_one()
        if not self.attachment_id:
            raise UserError(_('There is no file to download.'))
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{self.attachment_id.id}?download=true',
            'target': 'self',
        }

    def action_preview_window(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/document_management/preview/{self.id}',
            'target': 'new',
        }

    @api.model
    def create_from_upload(self, file_name, content, folder_id=False, mimetype=False):
        """Create a document from raw uploaded bytes.

        This helper is used by the Community drag-and-drop upload endpoint.
        It deliberately creates our own document + ir.attachment records instead
        of depending on Enterprise upload services.
        """
        safe_name = (file_name or _('Untitled Document')).split('/')[-1].split('\\')[-1]
        vals = {
            'name': safe_name,
            'type': 'binary',
            'file_name': safe_name,
        }
        if folder_id:
            folder = self.browse(int(folder_id)).exists()
            if folder and folder.type == 'folder':
                vals['folder_id'] = folder.id
        document = self.create(vals)
        attachment = self.env['ir.attachment'].sudo().create({
            'name': safe_name,
            'raw': content,
            'res_model': document._name,
            'res_id': document.id,
            'mimetype': mimetype,
        })
        document.attachment_id = attachment
        return document

    @api.model
    def create_quick_document(self, document_type, name=None, folder_id=False, url=False):
        """Create simple records from the in-app New dropdown."""
        vals = {
            'name': name or _('Untitled'),
            'type': document_type,
        }
        if folder_id:
            folder = self.browse(int(folder_id)).exists()
            if folder and folder.type == 'folder':
                vals['folder_id'] = folder.id
        if document_type == 'url':
            vals['url'] = url
        if document_type == 'binary':
            vals['file_name'] = vals['name']
        document = self.create(vals)
        return document

    @api.model
    def create_empty_spreadsheet(self, name=None, folder_id=False):
        """Create a real XLSX spreadsheet when openpyxl is available.

        The Community module does not depend on Enterprise Spreadsheet, but this
        gives the user an Excel-compatible file that can be previewed/downloaded
        immediately from our own viewer.
        """
        title = name or _('New Spreadsheet')
        if openpyxl:
            file_name = title if title.lower().endswith('.xlsx') else f'{title}.xlsx'
            workbook = openpyxl.Workbook()
            worksheet = workbook.active
            worksheet.title = 'Sheet1'
            worksheet.append(['Column A', 'Column B', 'Column C'])
            worksheet.append(['', '', ''])
            stream = io.BytesIO()
            workbook.save(stream)
            workbook.close()
            return self.create_from_upload(
                file_name,
                stream.getvalue(),
                folder_id=folder_id,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            )
        file_name = title if title.lower().endswith('.csv') else f'{title}.csv'
        content = b'Column A,Column B,Column C\n,,\n'
        return self.create_from_upload(
            file_name, content, folder_id=folder_id, mimetype='text/csv')

    def action_toggle_favorite(self):
        for document in self:
            document.is_favorited = not document.is_favorited

    def action_lock(self):
        self.ensure_one()
        if self.lock_uid and self.lock_uid != self.env.user \
                and not self.env.user.has_group(
                    'document_management.group_document_manager'):
            raise UserError(_('Locked by %s.', self.lock_uid.name))
        self.lock_uid = False if self.lock_uid else self.env.user

    def action_share(self):
        self.ensure_one()
        self.is_shared = True
        return {
            'type': 'ir.actions.act_window',
            'name': _('Share Document'),
            'res_model': 'document.document',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref(
                'document_management.document_document_view_form_share').id,
            'target': 'new',
        }

    def action_stop_sharing(self):
        self.write({'is_shared': False})
        # invalidate old links
        for document in self:
            document.access_token = uuid.uuid4().hex

    def action_archive_document(self):
        self.write({'active': False})

    # ------------------------------------------------------------------
    # Trash (delayed deletion)
    # ------------------------------------------------------------------
    @api.model
    def _get_deletion_delay(self):
        return int(self.env['ir.config_parameter'].sudo().get_str(
            'document_management.deletion_delay', 30))

    def action_move_to_trash(self):
        """Archive + schedule permanent deletion (like Enterprise trash)."""
        deletion_date = fields.Date.add(
            fields.Date.today(), days=self._get_deletion_delay())
        (self | self._get_descendants()).write({
            'active': False,
            'deletion_date': deletion_date,
        })

    def action_restore(self):
        (self | self._get_descendants()).write({
            'active': True,
            'deletion_date': False,
        })

    def _get_descendants(self):
        folders = self.filtered(lambda d: d.type == 'folder')
        if not folders:
            return self.browse()
        return self.with_context(active_test=False).search(
            [('id', 'child_of', folders.ids), ('id', 'not in', self.ids)])

    @api.autovacuum
    def _gc_trash(self):
        """Permanently delete trashed documents past their deletion date."""
        documents = self.with_context(active_test=False).search([
            ('active', '=', False),
            ('deletion_date', '!=', False),
            ('deletion_date', '<=', fields.Date.today()),
        ])
        # delete deepest first so folder unlink protection never triggers
        for document in documents.sorted(
                key=lambda d: len(d.parent_path or ''), reverse=True):
            document.unlink()

    # ------------------------------------------------------------------
    # Email gateway (upload documents by email, like Enterprise)
    # ------------------------------------------------------------------
    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values['alias_model_id'] = self.env['ir.model']._get_id(self._name)
        if self.id:
            values['alias_defaults'] = {'folder_id': self.id}
        return values

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        custom_values = dict(custom_values or {})
        custom_values.setdefault(
            'name', msg_dict.get('subject') or _('Mail Document'))
        custom_values.setdefault('type', 'binary')
        custom_values.setdefault('owner_id', False)
        if email_from := msg_dict.get('email_from'):
            partner = self.env['mail.thread'].sudo()._mail_find_partner_from_emails(
                [email_from])[0]
            if partner:
                custom_values.setdefault('partner_id', partner.id)
        return super().message_new(msg_dict, custom_values)

    def _message_post_after_hook(self, message):
        # Attach the first emailed file to this document; create sibling
        # documents (same folder) for any additional attachments.
        # Odoo 20 dropped the msg_vals argument from this hook.
        res = super()._message_post_after_hook(message)
        if self.type != 'binary' or self.attachment_id:
            return res
        attachments = message.attachment_ids.sorted('id')
        if not attachments:
            return res
        first, rest = attachments[0], attachments[1:]
        first.write({'res_model': self._name, 'res_id': self.id})
        self.write({'attachment_id': first.id, 'file_name': first.name})
        for attachment in rest:
            sibling = self.create({
                'name': attachment.name,
                'type': 'binary',
                'file_name': attachment.name,
                'folder_id': self.folder_id.id,
                'partner_id': self.partner_id.id,
                'owner_id': False,
            })
            attachment.write({'res_model': self._name, 'res_id': sibling.id})
            sibling.attachment_id = attachment
        return res

    # ------------------------------------------------------------------
    # Sharing helpers
    # ------------------------------------------------------------------
    def _is_share_valid(self, token):
        self.ensure_one()
        return (
            self.is_shared
            and token and self.access_token == token
            and (not self.share_deadline
                 or self.share_deadline >= fields.Date.today())
        )

    def _is_descendant_of(self, folder):
        """True if `self` lives (possibly nested) inside `folder`."""
        self.ensure_one()
        return (self.parent_path or '').startswith(folder.parent_path or 'x') \
            and self != folder
