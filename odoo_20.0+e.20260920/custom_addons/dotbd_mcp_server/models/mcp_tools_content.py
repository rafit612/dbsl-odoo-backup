import base64
import binascii

from odoo import models
from odoo.tools import html2plaintext

from ..core.errors import McpDenied, McpToolError
from ..core.tool import mcp_tool
from .mcp_tools_read import MODEL, UNTRUSTED

MAX_INLINE_TEXT = 100000
MAX_INLINE_BLOB = 1024 * 1024
MAX_UPLOAD = 10 * 1024 * 1024
RECORD_ID = {'type': 'integer', 'description': 'Record id.'}


class McpToolsContent(models.AbstractModel):
    _inherit = 'dotbd.mcp.server'

    def _parent_record(self, model, record_id, operation):
        target, _rule = self._gate(model, operation)
        record = target.browse(record_id).exists()
        if not record:
            raise McpToolError('%s record %s not found.' % (model, record_id))
        return record

    @mcp_tool('list_attachments', 'List the files attached to a record.',
              {'type': 'object', 'properties': {'model': MODEL, 'id': RECORD_ID},
               'required': ['model', 'id'], 'additionalProperties': False}, read_only=True)
    def tool_list_attachments(self, model, id):  # noqa: A002
        record = self._parent_record(model, id, 'read')
        record.check_access('read')
        files = self.env['ir.attachment'].search([('res_model', '=', model), ('res_id', '=', record.id)], limit=100)
        return {'attachments': [{'id': f.id, 'name': f.name, 'mimetype': f.mimetype, 'size': f.file_size} for f in files]}

    @mcp_tool('read_attachment', 'Read a file attached to a record. Returns text when possible, images inline, otherwise details only.' + UNTRUSTED,
              {'type': 'object', 'properties': {'id': {'type': 'integer', 'description': 'Attachment id.'}},
               'required': ['id'], 'additionalProperties': False}, read_only=True)
    def tool_read_attachment(self, id):  # noqa: A002
        attachment = self.env['ir.attachment'].browse(id).exists()
        if not attachment:
            raise McpToolError('Attachment not found.')
        attachment.check_access('read')
        if not attachment.res_model or not attachment.res_id or attachment.res_field:
            raise McpDenied('Only files attached to a record can be read through MCP.')
        self._parent_record(attachment.res_model, attachment.res_id, 'read')
        self._audit(record_ids=[attachment.id], count=1)
        info = {'id': attachment.id, 'name': attachment.name, 'mimetype': attachment.mimetype, 'size': attachment.file_size}
        mimetype = attachment.mimetype or ''
        if mimetype.startswith('text/') or mimetype in ('application/json', 'application/xml'):
            if attachment.file_size > 4 * MAX_INLINE_TEXT:
                return dict(info, note='This file is too large to read inline.')
            return dict(info, text=bytes(attachment.raw).decode('utf-8', errors='replace')[:MAX_INLINE_TEXT])
        if attachment.index_content and attachment.index_content != mimetype.split('/')[0]:
            return dict(info, text=attachment.index_content[:MAX_INLINE_TEXT])
        if mimetype.startswith('image/') and mimetype != 'image/svg+xml' and attachment.file_size <= MAX_INLINE_BLOB:
            return dict(info, base64=base64.b64encode(bytes(attachment.raw)).decode())
        return dict(info, note='No text is available for this file. Install attachment_indexation to read PDF and Office files.')

    @mcp_tool('upload_attachment', 'Attach a base64 file to a record.',
              {'type': 'object', 'properties': {
                  'model': MODEL, 'id': RECORD_ID, 'name': {'type': 'string'},
                  'data': {'type': 'string', 'description': 'File content as base64.'},
              }, 'required': ['model', 'id', 'name', 'data'], 'additionalProperties': False})
    def tool_upload_attachment(self, model, id, name, data):  # noqa: A002
        record = self._parent_record(model, id, 'write')
        record.check_access('write')
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise McpToolError('data is not valid base64.') from exc
        if len(raw) > MAX_UPLOAD:
            raise McpToolError('The file is larger than 10 MB.')
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': raw, 'res_model': model, 'res_id': record.id,
        })
        self._audit(record_ids=[record.id], count=1)
        return {'id': attachment.id, 'name': attachment.name, 'size': attachment.file_size}

    @mcp_tool('list_messages', 'Read the chatter of a record, newest first.' + UNTRUSTED,
              {'type': 'object', 'properties': {'model': MODEL, 'id': RECORD_ID, 'limit': {'type': 'integer'}},
               'required': ['model', 'id'], 'additionalProperties': False}, read_only=True)
    def tool_list_messages(self, model, id, limit=20):  # noqa: A002
        record = self._parent_record(model, id, 'read')
        if not hasattr(record, 'message_post'):
            raise McpToolError('%s has no chatter.' % model)
        record.check_access('read')
        messages = self.env['mail.message'].search(
            [('model', '=', model), ('res_id', '=', record.id), ('message_type', '!=', 'user_notification')],
            limit=max(1, min(limit or 20, 100)), order='date desc, id desc')
        return {'messages': [{
            'id': m.id, 'date': m.date, 'author': m.author_id.display_name or m.email_from,
            'type': m.message_type, 'subject': m.subject, 'body': html2plaintext(m.body or ''),
        } for m in messages]}

    @mcp_tool('post_message', "Post in a record's chatter. An internal note by default; 'comment' also notifies followers, if an administrator allows it.",
              {'type': 'object', 'properties': {
                  'model': MODEL, 'id': RECORD_ID, 'body': {'type': 'string', 'description': 'Plain text.'},
                  'kind': {'type': 'string', 'enum': ['note', 'comment']},
              }, 'required': ['model', 'id', 'body'], 'additionalProperties': False})
    def tool_post_message(self, model, id, body, kind='note'):  # noqa: A002
        record = self._parent_record(model, id, 'write')
        if not hasattr(record, 'message_post'):
            raise McpToolError('%s has no chatter.' % model)
        # A comment can email people outside the company, so a poisoned record could use it to send data out.
        if kind == 'comment' and not self._param_bool('allow_comments'):
            raise McpDenied("Messages that notify followers are off. Post a note instead, or ask an administrator.")
        # Each model says what its chatter needs. Checked here, not left to message_post.
        record.check_access(getattr(record, '_mail_post_access', 'write'))
        subtype = 'mail.mt_comment' if kind == 'comment' else 'mail.mt_note'
        message = record.message_post(body=body, message_type='comment', subtype_xmlid=subtype)
        self._audit(record_ids=[record.id], count=1)
        return {'id': message.id}
