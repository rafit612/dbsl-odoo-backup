# -*- coding: utf-8 -*-
"""AI assistant settings, on the kormiDotHRM configuration."""
from odoo import fields, models

# Defaults when the administrator leaves the model empty.
DEFAULT_MODELS = {
    'anthropic': 'claude-sonnet-5',
    'openai': 'gpt-5',
}
BASE_URL_HINT = ('OpenAI https://api.openai.com/v1 · Google Gemini '
                 'https://generativelanguage.googleapis.com/v1beta/openai · '
                 'Zhipu GLM https://open.bigmodel.cn/api/paas/v4')


class KormiConfig(models.Model):
    _inherit = 'kormi.config'

    ai_enabled = fields.Boolean(
        'Enable AI Assistant', default=False,
        help='Off until turned on. Needs a provider API key below.')
    ai_audience = fields.Selection([
        ('hr', 'HR officers and administrators'),
        ('managers', 'HR, administrators and managers'),
    ], string='Who May Ask', default='managers', required=True,
        help='Managers only ever see their own team: every answer is read '
             'with the asking person\'s own Odoo rights.')
    ai_provider = fields.Selection([
        ('anthropic', 'Anthropic (Claude)'),
        ('openai', 'OpenAI-compatible (OpenAI, Gemini, GLM, …)'),
    ], string='Provider', default='anthropic', required=True)
    ai_model = fields.Char(
        'Model', help='Empty: claude-sonnet-5 for Anthropic, gpt-5 for OpenAI.')
    ai_base_url = fields.Char(
        'API Base URL', help='OpenAI-compatible providers only. ' + BASE_URL_HINT)
    ai_api_key = fields.Char(
        'API Key', groups='dotbd_kormi_hr.group_kormi_admin', copy=False)
    ai_hourly_limit = fields.Integer(
        'Questions per Person per Hour', default=30,
        help='0 means no limit.')
    ai_key_set = fields.Boolean(compute='_compute_ai_key_set')
    ai_user_daily_tokens = fields.Integer(
        'Tokens per Person per Day', default=0,
        help='0 means no limit. When used up, the AI features hide for that person '
             'until tomorrow.')
    ai_monthly_tokens = fields.Integer(
        'Tokens per Month (company)', default=0,
        help='0 means no limit. When used up, every AI feature hides until next month.')
    ai_keep_days = fields.Integer(
        'Keep AI History (days)', default=90,
        help='Conversations, cached answers and the AI question log older than this are '
             'deleted automatically every day. 0 keeps them forever.')
    ai_storage_info = fields.Char('AI Storage', compute='_compute_ai_storage_info')
    ai_features_for_employees = fields.Boolean(
        'Self-service AI for employees', default=True,
        help='Receipt reading, payslip explanation and notification digest for every '
             'employee — each only ever reads the person\'s own data.')

    def _compute_ai_key_set(self):
        for config in self:
            config.ai_key_set = bool(config.sudo().ai_api_key)

    def _compute_ai_storage_info(self):
        cr = self.env.cr
        sizes = {}
        for table in ('kormi_ai_cache', 'kormi_ai_message', 'kormi_ai_conversation', 'kormi_ai_log'):
            cr.execute("SELECT to_regclass(%s)", (table,))
            if cr.fetchone()[0]:
                cr.execute("SELECT count(*), pg_total_relation_size(%s) FROM " + table, (table,))
                sizes[table] = cr.fetchone()
        total = sum(size for _count, size in sizes.values())
        text = '%.1f MB — %d cached answers, %d conversations, %d log rows' % (
            total / 1048576.0, sizes.get('kormi_ai_cache', (0, 0))[0],
            sizes.get('kormi_ai_conversation', (0, 0))[0], sizes.get('kormi_ai_log', (0, 0))[0])
        for config in self:
            config.ai_storage_info = text

    def _ai_notify(self, message):
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': 'AI storage', 'message': message, 'type': 'success',
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_ai_discuss_setup(self):
        """A Kormi AI chat in Discuss for everyone who may use the assistant."""
        self.ensure_one()
        Agent = self.env['kormi.ai.agent'].sudo()
        Bridge = self.env['kormi.ai.discuss'].sudo()
        cfg = Agent._config()
        added = 0
        for user in self.env['res.users'].sudo().search([('share', '=', False),
                                                          ('active', '=', True)]):
            role = Agent._role(user)
            if not role or (cfg.ai_audience == 'hr' and role == 'manager'):
                continue
            Bridge._chat_for(user)
            added += 1
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': 'Kormi AI in Discuss',
            'message': 'Kormi AI is in Discuss for %d people. They find it under Direct '
                       'Messages.' % added}}

    def action_ai_clear_cache(self):
        """Empty the AI cache (answers and daily results are made again when
        next asked). Images and voice are never kept there."""
        cache = self.env['kormi.ai.cache'].sudo().search([])
        count = len(cache)
        cache.unlink()
        return self._ai_notify('%d cached answers removed.' % count)

    def action_ai_clear_conversations(self):
        """Delete every saved conversation (people start fresh). Personal
        memories and the question log are kept."""
        conversations = self.env['kormi.ai.conversation'].sudo().search([])
        count = len(conversations)
        conversations.unlink()
        return self._ai_notify('%d conversations deleted.' % count)

    def _ai_model(self):
        self.ensure_one()
        return (self.ai_model or '').strip() or DEFAULT_MODELS[self.ai_provider]

    def action_ai_log(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'AI Questions',
            'res_model': 'kormi.ai.log',
            'view_mode': 'list,form',
        }
