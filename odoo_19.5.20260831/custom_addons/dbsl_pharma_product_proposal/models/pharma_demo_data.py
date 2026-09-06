# -*- coding: utf-8 -*-
###############################################################################
#
#    Dot BD Solutions Limited
#
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited(<https://www.dotbdsolutions.com>)
#    Author: Rafiur Rahman Rafit(<https://rafit.dmanfashion.com>)
#
###############################################################################
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import date, timedelta

# Marker embedded in executive_summary to identify demo-generated proposals.
# Avoids schema changes to the main model.
_DEMO_MARKER = '[PHARMA_DEMO_DATA]'

# Stage XML-ID fragments keyed by (workflow_code, sequence).
# Used for reliable stage resolution after module reinstalls.
_STAGE_XMLIDS = {
    'FDA': {
        10: 'stage_fda_draft',
        20: 'stage_fda_preclinical',
        30: 'stage_fda_ind',
        40: 'stage_fda_clinical_1',
        50: 'stage_fda_clinical_2',
        60: 'stage_fda_clinical_3',
        70: 'stage_fda_nda',
        80: 'stage_fda_review',
        90: 'stage_fda_approved',
    },
    'EMA': {
        10: 'stage_ema_draft',
        20: 'stage_ema_preclinical',
        30: 'stage_ema_cta',
        40: 'stage_ema_clinical',
        50: 'stage_ema_maa',
        60: 'stage_ema_validation',
        70: 'stage_ema_approved',
    },
    'DGDS': {
        10: 'stage_bd_new',
        20: 'stage_bd_factory',
        30: 'stage_bd_dgds_submit',
        40: 'stage_bd_dgds_approve',
        50: 'stage_bd_dtl_submit',
        60: 'stage_bd_dtl_approve',
        70: 'stage_bd_annexure',
    },
    'RELIANCE': {
        10: 'stage_rel_draft',
        20: 'stage_rel_preparation',
        30: 'stage_rel_reference',
        40: 'stage_rel_verification',
        50: 'stage_rel_approved',
    },
}

# One realistic drug per (workflow_code, stage_sequence).
# Tuples: (product_name, proposal_type, therapeutic_area, dosage_form, strength, indication)
_DEMO_DRUGS = {
    'FDA': {
        10: ('NeuroVex CR 50mg Tablet', 'new_medicine', 'CNS / Psychiatry', 'Controlled-Release Tablet', '50 mg',
             'Treatment-resistant Major Depressive Disorder. Phase I safety data pending.'),
        20: ('CardioShield-X 10mg', 'new_medicine', 'Cardiovascular', 'Tablet', '10 mg',
             'Selective Kv1.5 blocker for paroxysmal atrial fibrillation. Preclinical safety package complete.'),
        30: ('OncoGuard MAb 200mg/vial', 'new_medicine', 'Oncology / Immunotherapy', 'Lyophilized Powder for Injection', '200 mg/vial',
             'Anti-PD-L1 monoclonal antibody for metastatic NSCLC. IND submitted; 30-day review window active.'),
        40: ('DiabePlus 25mg', 'new_medicine', 'Endocrinology', 'Tablet', '25 mg',
             'Novel SGLT-3 inhibitor for Type 2 Diabetes Mellitus. Phase I safety & dose-escalation ongoing.'),
        50: ('ArthroEase Gel 1%', 'new_medicine', 'Rheumatology', 'Topical Gel', '1% w/w',
             'Selective COX-2/5-LOX dual inhibitor for osteoarthritis. Phase II efficacy data in analysis.'),
        60: ('PneumoClear 300mg', 'new_medicine', 'Pulmonology', 'Extended-Release Capsule', '300 mg',
             'Novel mucolytic-bronchodilator combination for COPD exacerbations. Phase III enrollment complete.'),
        70: ('NeuroCalm 15mg', 'new_medicine', 'Neurology', 'Orodispersible Tablet', '15 mg',
             'Selective GABA-A modulator for generalised anxiety disorder. NDA package submitted to FDA.'),
        80: ('ViraClear IV 500mg', 'new_medicine', 'Infectious Disease / Virology', 'Concentrate for Infusion', '500 mg/50 ml',
             'Broad-spectrum RNA polymerase inhibitor. Under active 12-month FDA primary scientific review.'),
        90: ('GlucoPatch 5mg/24h', 'new_medicine', 'Endocrinology', 'Transdermal Patch', '5 mg/24h',
             'Once-daily GLP-1 agonist patch for Type 2 Diabetes. FDA Marketing Authorization GRANTED.'),
    },
    'EMA': {
        10: ('BioArt-XR 100mg/ml Injection', 'new_medicine', 'Immunology / Rheumatology', 'Solution for Injection (pre-filled syringe)', '100 mg/ml',
             'Anti-IL-17A monoclonal antibody for moderate-to-severe rheumatoid arthritis. PRIME designation active.'),
        20: ('OcuLens Eye Drops 0.1%', 'new_medicine', 'Ophthalmology', 'Eye Drops Solution', '0.1% w/v',
             'Selective aldose reductase inhibitor for diabetic retinopathy. Preclinical toxicology complete.'),
        30: ('HepaBind 400mg', 'new_medicine', 'Hepatology / Gastroenterology', 'Film-Coated Tablet', '400 mg',
             'Selective FXR agonist for non-alcoholic steatohepatitis (NASH). CTA approved under EU Regulation 536/2014.'),
        40: ('AllerShield 5mg', 'new_medicine', 'Allergy / Immunology', 'Sublingual Tablet', '5 mg',
             'Novel H4-receptor antagonist for chronic spontaneous urticaria. Phase II/III trials ongoing in 22 EU centres.'),
        50: ('RheumAb 150mg/ml', 'new_medicine', 'Rheumatology', 'Pre-filled Pen', '150 mg/ml',
             'IL-6 receptor antagonist for ankylosing spondylitis. MAA dossier submitted Day 0; validation completed.'),
        60: ('MigraStop 50mg', 'new_medicine', 'Neurology / Pain', 'Tablet', '50 mg',
             'Selective CGRP receptor antagonist for acute migraine. EMA Day 120 List of Questions issued.'),
        70: ('BioArt-XR 100mg/ml (EU Approval)', 'new_medicine', 'Immunology / Rheumatology', 'Solution for Injection', '100 mg/ml',
             'Marketing Authorisation GRANTED by European Commission. Valid in all 27 EU + 3 EEA member states.'),
    },
    'DGDS': {
        10: ('Amocillin 500mg Capsule', 'generic_medicine', 'Anti-infective / Antibiotics', 'Hard Gelatin Capsule', '500 mg',
             'Generic amoxicillin trihydrate for bacterial infections. Reference product: Amoxil 500mg (GSK).'),
        20: ('Napa 500mg Tablet', 'generic_medicine', 'Pain Management / Antipyretic', 'Film-Coated Tablet', '500 mg',
             'Paracetamol 500mg for mild-to-moderate pain and fever. Factory recipe sent to DGDS for initial review.'),
        30: ('Seclo 20mg Capsule', 'generic_medicine', 'Gastroenterology', 'Enteric-Coated Capsule', '20 mg',
             'Generic omeprazole for peptic ulcer and GORD. Recipe dossier submitted to DGDS Drug Registration Cell.'),
        40: ('Ciprosin 500mg Tablet', 'generic_medicine', 'Anti-infective / Antibiotics', 'Film-Coated Tablet', '500 mg',
             'Generic ciprofloxacin HCl for gram-negative infections. DGDS recipe approval in progress.'),
        50: ('Metforal 500mg Tablet', 'generic_medicine', 'Endocrinology / Diabetes', 'Film-Coated Tablet', '500 mg',
             'Generic metformin HCl for Type 2 Diabetes. Submitted to Drug Testing Laboratory (DTL) for batch analysis.'),
        60: ('Azirom 250mg Tablet', 'generic_medicine', 'Anti-infective / Antibiotics', 'Film-Coated Tablet', '250 mg',
             'Generic azithromycin for community-acquired pneumonia. DTL batch analysis PASSED; certificate issued.'),
        70: ('Losacor 50mg Tablet', 'generic_medicine', 'Cardiovascular', 'Film-Coated Tablet', '50 mg',
             'Generic losartan potassium for hypertension. Approved Annexure issued by DGDS — drug registration complete.'),
    },
    'RELIANCE': {
        10: ('Generic Metformin 500mg', 'generic_medicine', 'Endocrinology / Diabetes', 'Film-Coated Tablet', '500 mg',
             'WHO Prequalification confirmed. Reference approval: US FDA NDA #021202. Dossier preparation initiated.'),
        20: ('Ivermectin 3mg Tablet', 'generic_medicine', 'Parasitology / Tropical Medicine', 'Tablet', '3 mg',
             'WHO-prequalified antiparasitic. Proof-of-reference dossier being compiled (FDA + WHO PQ certificates).'),
        30: ('Artemether/Lumefantrine 20/120mg', 'generic_medicine', 'Infectious Disease / Malaria', 'Dispersible Tablet', '20/120 mg',
             'WHO Essential Medicine. Proof of EMA approval (Riamet) and WHO PQ submitted to local RA.'),
        40: ('Rifampicin 300mg Capsule', 'generic_medicine', 'Infectious Disease / TB', 'Hard Gelatin Capsule', '300 mg',
             'First-line anti-tuberculosis drug. Local agency verifying product is identical to WHO-PQ reference.'),
        50: ('Albendazole 400mg Tablet', 'generic_medicine', 'Parasitology / NTDs', 'Chewable Tablet', '400 mg',
             'Abbreviated approval GRANTED via WHO Reliance. Reference: EMA opinion + WHO PQ. MA No: WR-2024-1104.'),
    },
}


class PharmaDemoDataWizard(models.TransientModel):
    _name = 'pharma.demo.data'
    _description = 'Pharma Demo Data Manager'

    # ── Workflow selection ────────────────────────────────────────────
    include_fda = fields.Boolean(
        string='US FDA Direct Route',
        default=True,
        help='Generate one demo proposal for each stage of the FDA workflow.'
    )
    include_ema = fields.Boolean(
        string='EU EMA Centralized Procedure',
        default=True,
        help='Generate one demo proposal for each stage of the EMA workflow.'
    )
    include_dgds = fields.Boolean(
        string='Bangladesh DGDS Standard',
        default=True,
        help='Generate one demo proposal for each stage of the DGDS workflow.'
    )
    include_reliance = fields.Boolean(
        string='WHO Reliance Pathway',
        default=True,
        help='Generate one demo proposal for each stage of the WHO Reliance workflow.'
    )

    # ── Assignment ───────────────────────────────────────────────────
    employee_id = fields.Many2one(
        'hr.employee',
        string='Proposer',
        required=True,
        help='Employee set as the Proposer on every generated proposal.',
    )
    user_id = fields.Many2one(
        'res.users',
        string='Responsible',
        required=True,
        default=lambda self: self.env.uid,
        help='User set as Responsible on every generated proposal.',
    )
    proposal_date = fields.Date(
        string='Proposal Date',
        default=fields.Date.context_today,
    )

    # ── Status ───────────────────────────────────────────────────────
    existing_demo_count = fields.Integer(
        string='Existing Demo Proposals',
        compute='_compute_existing_demo_count',
    )

    @api.depends('include_fda', 'include_ema', 'include_dgds', 'include_reliance')
    def _compute_existing_demo_count(self):
        count = self.env['pharma.product.proposal'].sudo().search_count([
            ('executive_summary', 'like', _DEMO_MARKER),
        ])
        for rec in self:
            rec.existing_demo_count = count

    # ── Private helpers ──────────────────────────────────────────────
    def _get_workflow(self, code):
        return self.env['pharma.proposal.workflow'].sudo().search(
            [('code', '=', code)], limit=1
        )

    def _get_stage(self, workflow_code, sequence):
        """Resolve stage via XML-ID first, then fallback to domain search."""
        xmlid_fragment = _STAGE_XMLIDS.get(workflow_code, {}).get(sequence)
        if xmlid_fragment:
            stage = self.env.ref(
                'dbsl_pharma_product_proposal.%s' % xmlid_fragment,
                raise_if_not_found=False
            )
            if stage:
                return stage
        workflow = self._get_workflow(workflow_code)
        if not workflow:
            return self.env['pharma.proposal.stage']
        return self.env['pharma.proposal.stage'].sudo().search([
            ('workflow_id', '=', workflow.id),
            ('sequence', '=', sequence),
            ('is_cancelled', '=', False),
        ], limit=1)

    def _selected_codes(self):
        codes = []
        if self.include_fda:
            codes.append('FDA')
        if self.include_ema:
            codes.append('EMA')
        if self.include_dgds:
            codes.append('DGDS')
        if self.include_reliance:
            codes.append('RELIANCE')
        return codes

    def _build_approval_history(self, proposal, stages):
        """Log each stage transition as an approval history record."""
        History = self.env['pharma.proposal.approval.history'].sudo()
        prev = None
        for stage in stages:
            if prev:
                History.create({
                    'proposal_id': proposal.id,
                    'from_stage_id': prev.id,
                    'to_stage_id': stage.id,
                    'user_id': self.env.uid,
                    'action_type': 'advance',
                    'note': 'Demo: advanced from %s to %s.' % (prev.name, stage.name),
                })
            prev = stage

    # ── Main actions ─────────────────────────────────────────────────
    def action_generate_demo_data(self):
        """
        Create one pharma.product.proposal per active (non-cancelled) stage
        of each selected workflow, with realistic pharmaceutical content.
        Each proposal gets one proposal.order line and full approval history
        showing the journey up to that stage.
        """
        self.ensure_one()
        codes = self._selected_codes()
        if not codes:
            raise UserError(_('Please select at least one workflow.'))

        Proposal = self.env['pharma.product.proposal'].sudo()
        ProposalOrder = self.env['proposal.order'].sudo()
        total = 0

        for code in codes:
            workflow = self._get_workflow(code)
            if not workflow:
                continue

            # All non-cancelled stages, ordered by sequence
            stages = self.env['pharma.proposal.stage'].sudo().search([
                ('workflow_id', '=', workflow.id),
                ('is_cancelled', '=', False),
            ], order='sequence asc')

            drug_map = _DEMO_DRUGS.get(code, {})

            # Deadline offsets cycle through alert levels: overdue → critical → warning → upcoming → no deadline
            deadline_offsets = [-5, -1, 0, 3, 7, 12, None, None]
            today = date.today()

            for idx, stage in enumerate(stages):
                drug = drug_map.get(stage.sequence)
                if drug:
                    prod_name, prop_type, therapeutic, dosage_form, strength, indication = drug
                else:
                    prod_name = 'Demo Drug – %s Stage %d' % (code, stage.sequence)
                    prop_type = 'new_medicine'
                    therapeutic = 'General Pharmaceutics'
                    dosage_form = 'Tablet'
                    strength = '10 mg'
                    indication = 'Demo record generated for module exploration.'

                # Build a human-readable status label for the summary
                status = 'APPROVED' if stage.is_approved else 'IN PROGRESS'

                # Assign a deadline unless stage is approved/cancelled (no point alerting)
                offset = deadline_offsets[idx % len(deadline_offsets)]
                if not stage.is_approved and not stage.is_cancelled and offset is not None:
                    deadline = today + timedelta(days=offset)
                else:
                    deadline = False

                proposal = Proposal.create({
                    'workflow_id': workflow.id,
                    'stage_id': stage.id,       # explicit → bypasses auto-start logic
                    'employee_id': self.employee_id.id,
                    'user_id': self.user_id.id,
                    'proposal_date': self.proposal_date,
                    'proposal_deadline': deadline,
                    'executive_summary': (
                        '%s\n'
                        'Product: %s\n'
                        'Workflow: %s\n'
                        'Current Stage: %s  [%s]\n\n'
                        '%s'
                    ) % (
                        _DEMO_MARKER, prod_name,
                        workflow.name, stage.name, status,
                        indication,
                    ),
                    'proposal_description': (
                        'Pharmaceutical product: %s\n'
                        'Dosage Form: %s | Strength: %s\n'
                        'Therapeutic Area: %s'
                    ) % (prod_name, dosage_form, strength, therapeutic),
                    'market_analysis': (
                        'Demo market analysis for %s.\n'
                        'This record was auto-generated by the Demo Data Manager to '
                        'illustrate the %s regulatory pathway.'
                    ) % (prod_name, workflow.name),
                })

                ProposalOrder.create({
                    'proposal_product_id': proposal.id,
                    'proposal_type': prop_type,
                    'description': prod_name,
                    'therapeutic_area': therapeutic,
                    'dosage_form': dosage_form,
                    'strength': strength,
                    'indication': indication,
                    'quantity': 1000,
                    'regulatory_notes': (
                        'Demo record — %s workflow, stage: %s.'
                    ) % (workflow.name, stage.name),
                })

                # Build history: show the full journey up to this stage
                traversed = stages.filtered(lambda s: s.sequence <= stage.sequence)
                self._build_approval_history(proposal, traversed)

                total += 1

        if total == 0:
            raise UserError(_(
                'No workflows found. Ensure the module is fully installed '
                'with its default data.'
            ))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Demo Data Generated!'),
                'message': _(
                    '%d demo proposals created across %d workflow(s). '
                    'Go to Product Proposals to explore them.'
                ) % (total, len(codes)),
                'sticky': True,
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_clear_demo_data(self):
        """
        Remove all demo proposals (tagged by _DEMO_MARKER).
        proposal.order lines are unlinked first (no cascade on that model).
        pharma.proposal.approval.history cascades automatically.
        """
        self.ensure_one()
        demo_proposals = self.env['pharma.product.proposal'].sudo().search([
            ('executive_summary', 'like', _DEMO_MARKER),
        ])
        if not demo_proposals:
            raise UserError(_('No demo data found in the system.'))

        count = len(demo_proposals)

        # Manually unlink proposal.order lines first (no cascade on proposal_product_id)
        self.env['proposal.order'].sudo().search([
            ('proposal_product_id', 'in', demo_proposals.ids),
        ]).unlink()

        # Delete proposals (approval history cascades automatically)
        demo_proposals.unlink()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Demo Data Cleared'),
                'message': _('%d demo proposals and all related data have been removed.') % count,
                'sticky': False,
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_view_demo_proposals(self):
        """Open the proposal list filtered to demo records only."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Demo Proposals'),
            'res_model': 'pharma.product.proposal',
            'view_mode': 'list,kanban,form',
            'domain': [('executive_summary', 'like', _DEMO_MARKER)],
        }
