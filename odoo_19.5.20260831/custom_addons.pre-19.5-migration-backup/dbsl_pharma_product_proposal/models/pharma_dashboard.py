# -*- coding: utf-8 -*-
from odoo import api, models
from datetime import date
from dateutil.relativedelta import relativedelta


class PharmaDashboard(models.AbstractModel):
    _name = 'pharma.dashboard'
    _description = 'Pharma Dashboard Data Provider'

    @api.model
    def get_dashboard_data(self, date_filter='all'):
        user = self.env.user
        is_admin = user.has_group('dbsl_pharma_product_proposal.group_pharma_admin')
        is_manager = user.has_group('dbsl_pharma_product_proposal.group_pharma_manager')
        base = self._base_domain()
        filtered = base + self._date_domain(date_filter)

        return {
            'user': {'name': user.name, 'is_admin': is_admin, 'is_manager': is_manager},
            'kpis': self._kpis(filtered, base),
            'pipeline': self._pipeline(base),
            'by_workflow': self._by_workflow(filtered),
            'by_type': self._by_type(filtered),
            'monthly_trend': self._monthly_trend(base),
            'therapeutic_areas': self._therapeutic_areas(filtered),
            'approval_rates': self._approval_rates(base),
            'recent_activity': self._recent_activity(base),
            'deadline_alerts': self._deadline_alerts(base),
            'ectd_modules': self._ectd_modules(base),
        }

    # ── Domains ──────────────────────────────────────────────────────

    def _base_domain(self):
        user = self.env.user
        if user.has_group('dbsl_pharma_product_proposal.group_pharma_admin') or \
                user.has_group('dbsl_pharma_product_proposal.group_pharma_manager'):
            return []
        return [('workflow_id.user_access_ids.user_id', '=', user.id)]

    def _date_domain(self, date_filter):
        today = date.today()
        if date_filter == 'this_month':
            return [('proposal_date', '>=', today.replace(day=1).isoformat())]
        if date_filter == 'this_quarter':
            m = ((today.month - 1) // 3) * 3 + 1
            return [('proposal_date', '>=', today.replace(month=m, day=1).isoformat())]
        if date_filter == 'this_year':
            return [('proposal_date', '>=', today.replace(month=1, day=1).isoformat())]
        return []

    # ── KPIs ─────────────────────────────────────────────────────────

    def _kpis(self, filtered, base):
        P = self.env['pharma.product.proposal']
        total = P.search_count(filtered)
        approved = P.search_count(filtered + [('is_approved', '=', True)])
        cancelled = P.search_count(filtered + [('stage_id.is_cancelled', '=', True)])
        in_progress = max(total - approved - cancelled, 0)

        if base:
            wf_ids = set(P.search(base).mapped('workflow_id').ids)
            wf_count = len(wf_ids)
        else:
            wf_count = self.env['pharma.proposal.workflow'].search_count([('active', '=', True)])

        country_count = self.env['pharma.country.standard'].search_count([])
        return {
            'total': total, 'approved': approved,
            'in_progress': in_progress, 'cancelled': cancelled,
            'workflows': wf_count, 'countries': country_count,
        }

    # ── Pipeline ─────────────────────────────────────────────────────

    def _pipeline(self, base):
        if base:
            wf_ids = list(set(
                self.env['pharma.product.proposal'].search(base).mapped('workflow_id').ids
            ))
            workflows = self.env['pharma.proposal.workflow'].browse(wf_ids).sorted('sequence')
        else:
            workflows = self.env['pharma.proposal.workflow'].search(
                [('active', '=', True)], order='sequence'
            )

        result = []
        for wf in workflows:
            stages = self.env['pharma.proposal.stage'].search(
                [('workflow_id', '=', wf.id), ('is_cancelled', '=', False)],
                order='sequence'
            )
            stage_data = []
            for st in stages:
                count = self.env['pharma.product.proposal'].search_count(
                    base + [('stage_id', '=', st.id)]
                )
                stage_data.append({
                    'id': st.id, 'name': st.name, 'count': count,
                    'is_approved': st.is_approved, 'is_starting': st.is_starting,
                })
            result.append({
                'id': wf.id, 'name': wf.name,
                'code': wf.code or wf.name[:4].upper(),
                'stages': stage_data,
                'total': sum(s['count'] for s in stage_data),
            })
        return result

    # ── Charts ───────────────────────────────────────────────────────

    def _by_workflow(self, domain):
        workflows = self.env['pharma.proposal.workflow'].search(
            [('active', '=', True)], order='sequence'
        )
        result = []
        for wf in workflows:
            count = self.env['pharma.product.proposal'].search_count(
                domain + [('workflow_id', '=', wf.id)]
            )
            result.append({'label': wf.name, 'code': wf.code or '', 'count': count, 'id': wf.id})
        return [r for r in result if r['count'] > 0]

    def _by_type(self, domain):
        type_labels = {
            'new_medicine': 'New Medicine',
            'generic_medicine': 'Generic Medicine',
            'medicine_variation': 'Variation',
            'otc_product': 'OTC Product',
            'medical_device': 'Medical Device',
            'pharmaceutical_raw_material': 'Raw Material',
        }
        proposals = self.env['pharma.product.proposal'].search(domain)
        counts = {}
        for o in self.env['proposal.order'].search(
            [('proposal_product_id', 'in', proposals.ids)]
        ):
            counts[o.proposal_type] = counts.get(o.proposal_type, 0) + 1
        result = [
            {'label': label, 'count': counts[key]}
            for key, label in type_labels.items() if key in counts
        ]
        return sorted(result, key=lambda x: x['count'], reverse=True)

    def _monthly_trend(self, base):
        today = date.today()
        result = []
        for i in range(11, -1, -1):
            d = today - relativedelta(months=i)
            start = d.replace(day=1).isoformat()
            end = (d.replace(day=1) + relativedelta(months=1) - relativedelta(days=1)).isoformat()
            count = self.env['pharma.product.proposal'].search_count(
                base + [('proposal_date', '>=', start), ('proposal_date', '<=', end)]
            )
            result.append({'month': d.strftime('%b %y'), 'count': count})
        return result

    def _therapeutic_areas(self, domain):
        proposals = self.env['pharma.product.proposal'].search(domain)
        orders = self.env['proposal.order'].search([
            ('proposal_product_id', 'in', proposals.ids),
            ('therapeutic_area', '!=', False),
        ])
        counts = {}
        for o in orders:
            area = (o.therapeutic_area or '').strip()
            if area:
                counts[area] = counts.get(area, 0) + 1
        top = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:8]
        return [{'label': k, 'count': v} for k, v in top]

    def _approval_rates(self, base):
        workflows = self.env['pharma.proposal.workflow'].search(
            [('active', '=', True)], order='sequence'
        )
        result = []
        for wf in workflows:
            total = self.env['pharma.product.proposal'].search_count(
                base + [('workflow_id', '=', wf.id)]
            )
            if not total:
                continue
            approved = self.env['pharma.product.proposal'].search_count(
                base + [('workflow_id', '=', wf.id), ('is_approved', '=', True)]
            )
            result.append({
                'id': wf.id, 'name': wf.name, 'code': wf.code or '',
                'total': total, 'approved': approved,
                'rate': round((approved / total) * 100),
            })
        return result

    # ── Activity & Alerts ────────────────────────────────────────────

    def _recent_activity(self, base):
        proposal_ids = self.env['pharma.product.proposal'].search(base).ids
        history = self.env['pharma.proposal.approval.history'].search(
            [('proposal_id', 'in', proposal_ids)],
            order='date desc', limit=10,
        )
        result = []
        for h in history:
            result.append({
                'proposal_id': h.proposal_id.id,
                'proposal_name': h.proposal_id.name,
                'user': h.user_id.name if h.user_id else '',
                'from_stage': h.from_stage_id.name if h.from_stage_id else '',
                'to_stage': h.to_stage_id.name if h.to_stage_id else '',
                'action_type': h.action_type,
                'date': h.date.strftime('%d %b, %H:%M') if h.date else '',
            })
        return result

    def _deadline_alerts(self, base):
        today = date.today()
        cutoff = (today + relativedelta(days=14)).isoformat()
        proposals = self.env['pharma.product.proposal'].search(
            base + [
                ('proposal_deadline', '!=', False),
                ('proposal_deadline', '<=', cutoff),
                ('is_approved', '=', False),
                ('stage_id.is_cancelled', '=', False),
            ],
            order='proposal_deadline asc', limit=10,
        )
        result = []
        for p in proposals:
            delta = (p.proposal_deadline - today).days
            if delta < 0:
                status = 'overdue'
            elif delta <= 3:
                status = 'critical'
            elif delta <= 7:
                status = 'warning'
            else:
                status = 'upcoming'
            result.append({
                'id': p.id, 'name': p.name,
                'workflow': p.workflow_id.name if p.workflow_id else '',
                'stage': p.stage_id.name if p.stage_id else '',
                'deadline': p.proposal_deadline.strftime('%d %b %Y'),
                'days_delta': delta, 'status': status,
            })
        return result

    def _ectd_modules(self, base):
        labels = {
            'module1': 'Module 1 — Regional Admin',
            'module2': 'Module 2 — Summaries (QSE)',
            'module3': 'Module 3 — Quality (CMC)',
            'module4': 'Module 4 — Non-clinical',
            'module5': 'Module 5 — Clinical',
        }
        proposals = self.env['pharma.product.proposal'].search(
            base + [('stage_id.ectd_module', 'not in', [False, 'none'])]
        )
        counts = {}
        for p in proposals:
            mod = p.stage_id.ectd_module
            if mod and mod != 'none':
                counts[mod] = counts.get(mod, 0) + 1
        result = [
            {'code': k, 'label': labels[k], 'count': v}
            for k, v in counts.items() if k in labels
        ]
        return sorted(result, key=lambda x: x['count'], reverse=True)
