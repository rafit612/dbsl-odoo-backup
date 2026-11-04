import base64
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from .common import McpFixture


class Unserialisable:
    pass


@tagged('post_install', '-at_install')
class TestReadTools(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()

    def test_list_models_shows_only_exposed(self):
        _err, data = self.call('list_models')
        self.assertEqual([row['model'] for row in data['models']], ['res.partner'])
        self.assertEqual(data['models'][0]['operations'], ['read'])

    def test_describe_model(self):
        _err, data = self.call('describe_model', model='res.partner', keyword='email')
        self.assertIn('email', [row['name'] for row in data['fields']])

    def test_search_default_fields_are_small(self):
        _err, data = self.call('search_records', model='res.partner', domain=[['id', '=', self.partner.id]])
        row = data['records'][0]
        self.assertEqual(data['total'], 1)
        self.assertEqual(row['name'], 'Acme MCP')
        self.assertIn('/odoo/res.partner/%d' % self.partner.id, row['url'])
        self.assertLess(len(row), 25)
        self.assertNotIn('message_ids', row)

    def test_limit_capped_by_rule(self):
        self.partner_rule.max_limit = 1
        self.env['res.partner'].create([{'name': 'Bulk %d' % i} for i in range(3)])
        _err, data = self.call('search_records', model='res.partner', limit=500)
        self.assertEqual(data['limit'], 1)
        self.assertEqual(len(data['records']), 1)
        self.assertRefused('search_records', model='res.partner', limit=0)
        self.assertRefused('read_records', 'At most', model='res.partner', ids=[1, 2, 3])

    def test_bad_input_returns_error_not_crash(self):
        self.assertRefused('search_records', 'Invalid domain', model='res.partner', domain=['nope'])
        self.assertRefused('search_records', 'Unknown model', model='no.such.model')
        self.assertRefused('search_records', 'Unknown field', model='res.partner', domain=[['nope', '=', 1]])
        self.assertRefused('search_records', 'Unknown argument', model='res.partner', sudo=True)
        self.assertRefused('nonexistent_tool', 'Unknown tool')
        self.assertRefused('search_records', 'Unknown field', model='res.partner', order='name; drop table res_partner')
        self.assertRefused('search_records', 'Invalid order', model='res.partner', order='name desc, id drop')
        self.assertRefused('read_records', 'not found', model='res.partner', ids=[99999999])

    def test_aggregate(self):
        _err, data = self.call('aggregate_records', model='res.partner', domain=[['id', '=', self.partner.id]], group_by=['name'])
        self.assertEqual(data['groups'][0]['__count'], 1)

    def test_name_search_and_chatgpt_tools(self):
        _err, data = self.call('name_search', model='res.partner', name='Acme MCP')
        self.assertEqual(data['results'][0]['id'], self.partner.id)
        _err, found = self.call('search', query='Acme MCP')
        self.assertEqual(found['results'][0]['id'], 'res.partner:%d' % self.partner.id)
        _err, record = self.call('fetch', id=found['results'][0]['id'])
        self.assertIn('Acme MCP', record['text'])
        self.assertRefused('fetch', 'not exposed', id='res.currency:1')

    def test_whoami_and_companies(self):
        _err, data = self.call('whoami')
        self.assertEqual(data['login'], 'mcp_user')
        self.assertFalse(data['read_only'])
        _err, data = self.call('list_companies')
        self.assertEqual(data['current_company_id'], self.env.company.id)

    def test_resources(self):
        models_json = self.server._read_resource('odoo://models')
        self.assertIn('res.partner', models_json['contents'][0]['text'])
        record_json = self.server._read_resource('odoo://res.partner/%d' % self.partner.id)
        self.assertIn('Acme MCP', record_json['contents'][0]['text'])

    def test_prompts(self):
        self.assertEqual(len(self.server._list_prompts()), 2)
        out = self.server._get_prompt('analyze-record', {'model': 'res.partner', 'id': 1})
        self.assertIn('res.partner', out['messages'][0]['content']['text'])


@tagged('post_install', '-at_install')
class TestWriteTools(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True, 'allow_unlink': True})

    def test_create_update_delete(self):
        _err, data = self.call('create_records', model='res.partner', records=[{'name': 'New One'}, {'name': 'New Two'}])
        ids = [row['id'] for row in data['created']]
        self.assertEqual(len(ids), 2)
        _err, data = self.call('update_records', model='res.partner', ids=ids, values={'city': 'Dhaka'})
        self.assertEqual(data['updated'], 2)
        self.assertEqual(self.env['res.partner'].browse(ids).mapped('city'), ['Dhaka', 'Dhaka'])
        _err, data = self.call('delete_records', model='res.partner', ids=ids)
        self.assertEqual(data['deleted'], 2)
        self.assertFalse(self.env['res.partner'].browse(ids).exists())

    def test_failed_create_rolls_back_whole_batch(self):
        before = self.env['res.partner'].search_count([])
        self.assertRefused('create_records', model='res.partner', records=[{'name': 'Fine'}, {'email': 'no name'}])
        self.assertEqual(self.env['res.partner'].search_count([]), before)

    def test_x2many_commands_are_refused(self):
        """Raw commands could create or delete records on models the AI cannot see."""
        self.assertRefused('update_records', 'list of ids', model='res.partner', ids=[self.partner.id],
                           values={'child_ids': [[2, self.partner.id, 0]]})
        self.assertRefused('create_records', 'list of ids', model='res.partner',
                           records=[{'name': 'x', 'child_ids': [[0, 0, {'name': 'y'}]]}])

    def test_batch_is_capped(self):
        self.env['ir.config_parameter'].sudo().set_str('dotbd_mcp_server.max_batch', '1')
        self.assertRefused('create_records', 'between', model='res.partner', records=[{'name': 'a'}, {'name': 'b'}])

    def test_chatter(self):
        _err, posted = self.call('post_message', model='res.partner', id=self.partner.id, body='<b>hello</b> from AI')
        message = self.env['mail.message'].browse(posted['id'])
        self.assertEqual(message.subtype_id, self.env.ref('mail.mt_note'))
        self.assertIn('&lt;b&gt;', str(message.body))
        _err, data = self.call('list_messages', model='res.partner', id=self.partner.id)
        self.assertIn('hello', data['messages'][0]['body'])

    def test_chatter_needs_write(self):
        self.partner_rule.allow_write = False
        self.assertRefused('post_message', "Operation 'write'", model='res.partner', id=self.partner.id, body='x')


@tagged('post_install', '-at_install')
class TestMethods(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()

    def test_rule_refuses_generic_methods_at_save(self):
        for method in ('unlink', 'write', 'sudo', 'browse', '_write', 'web_save', 'search_read', 'read', 'with_user', 'export_data', 'get_views', 'nope'):
            with self.assertRaises(ValidationError, msg=method):
                self.partner_rule.allowed_methods = method

    def test_call_only_listed_method(self):
        self.partner_rule.write({'allow_method': True, 'allowed_methods': 'address_get'})
        _err, data = self.call('call_method', model='res.partner', method='address_get', ids=[self.partner.id])
        self.assertIn('contact', data['result'])
        self.assertRefused('call_method', 'not allowed', model='res.partner', method='action_archive', ids=[self.partner.id])

    def test_unserialisable_result_rolls_back(self):
        """The AI is told it failed, so the write must not stay."""
        Partner = type(self.env['res.partner'])
        def address_get(records, adr_pref=None):
            records.write({'city': 'Should not stay'})
            return {'bad': object.__new__(Unserialisable)}
        self.partner_rule.write({'allow_method': True, 'allowed_methods': 'address_get'})
        with patch.object(Partner, 'address_get', address_get), patch('odoo.addons.dotbd_mcp_server.models.mcp_server.json_default', side_effect=TypeError('nope')):
            self.assertRefused('call_method', model='res.partner', method='address_get', ids=[self.partner.id])
        self.env.invalidate_all()
        self.assertNotEqual(self.partner.city, 'Should not stay')

    def test_context_kwarg_refused(self):
        self.partner_rule.write({'allow_method': True, 'allowed_methods': 'address_get'})
        self.assertRefused('call_method', 'context', model='res.partner', method='address_get',
                           ids=[self.partner.id], kwargs={'context': {'active_test': False}})

    def test_rule_edited_by_sql_is_still_checked_at_call(self):
        self.partner_rule.allow_method = True
        self.env.cr.execute('UPDATE dotbd_mcp_model SET allowed_methods = %s WHERE id = %s', ('unlink', self.partner_rule.id))
        self.partner_rule.invalidate_recordset()
        self.assertRefused('call_method', 'not allowed', model='res.partner', method='unlink', ids=[self.partner.id])
        self.assertTrue(self.partner.exists())


@tagged('post_install', '-at_install')
class TestAttachments(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.note = cls.env['ir.attachment'].create({
            'name': 'note.txt', 'raw': b'hello file', 'mimetype': 'text/plain', 'res_model': 'res.partner', 'res_id': cls.partner.id,
        })

    def test_list_and_read(self):
        _err, data = self.call('list_attachments', model='res.partner', id=self.partner.id)
        self.assertEqual(data['attachments'][0]['name'], 'note.txt')
        _err, data = self.call('read_attachment', id=self.note.id)
        self.assertEqual(data['text'], 'hello file')

    def test_parent_must_be_exposed(self):
        self.partner_rule.active = False
        self.assertRefused('read_attachment', 'not exposed', id=self.note.id)

    def test_orphan_attachment_refused(self):
        orphan = self.env['ir.attachment'].with_user(self.mcp_user).create({'name': 'orphan', 'raw': b'x'})
        self.assertRefused('read_attachment', 'attached to a record', id=orphan.id)

    def test_upload(self):
        self.partner_rule.allow_write = True
        data64 = base64.b64encode(b'uploaded').decode()
        _err, data = self.call('upload_attachment', model='res.partner', id=self.partner.id, name='u.txt', data=data64)
        self.assertEqual(self.env['ir.attachment'].browse(data['id']).raw.content, b'uploaded')
        self.assertRefused('upload_attachment', 'base64', model='res.partner', id=self.partner.id, name='u', data='***')

    def test_upload_needs_write(self):
        self.assertRefused('upload_attachment', "Operation 'write'", model='res.partner', id=self.partner.id, name='u', data='eA==')


@tagged('post_install', '-at_install')
class TestCustomTools(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.action = cls.env['ir.actions.server'].create({
            'name': 'Echo', 'model_id': cls.env['ir.model']._get('res.partner').id, 'state': 'code',
            'code': "env['res.partner'].browse(mcp_args['id']).write({'city': mcp_args['city']})",
        })
        cls.tool = cls.env['dotbd.mcp.custom.tool'].create({
            'name': 'set_city', 'description': 'Set the city.', 'action_id': cls.action.id,
            'group_ids': [(4, cls.env.ref('dotbd_mcp_server.group_mcp_user').id)],
            'input_schema': '{"type": "object", "properties": {"id": {"type": "integer"}, "city": {"type": "string"}},'
                            ' "required": ["id", "city"], "additionalProperties": false}',
        })

    def test_listed_and_run_as_user(self):
        names = [tool['name'] for tool in self.server._list_tools()]
        self.assertIn('set_city', names)
        is_error, _data = self.call('set_city', id=self.partner.id, city='Khulna')
        self.assertFalse(is_error)
        self.assertEqual(self.partner.city, 'Khulna')
        self.assertEqual(self.partner.write_uid, self.mcp_user)

    def test_schema_checked(self):
        self.assertRefused('set_city', 'Missing required', id=self.partner.id)

    def test_other_group_cannot_see_or_run(self):
        self.tool.group_ids = self.env.ref('base.group_system')
        self.assertNotIn('set_city', [tool['name'] for tool in self.server._list_tools()])
        self.assertRefused('set_city', 'Unknown tool', id=self.partner.id, city='x')

    def test_read_only_session_cannot_run_write_tool(self):
        read_only = self.server.with_context(mcp_scope='mcp:read')
        self.assertNotIn('set_city', [tool['name'] for tool in read_only._list_tools()])
        self.assertRefused('set_city', 'read-only', server=read_only, id=self.partner.id, city='x')

    def test_builtin_name_refused(self):
        with self.assertRaises(ValidationError):
            self.tool.name = 'search_records'
