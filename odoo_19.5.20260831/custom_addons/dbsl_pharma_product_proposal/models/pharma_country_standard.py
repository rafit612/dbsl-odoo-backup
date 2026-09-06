# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

class PharmaCountryStandard(models.Model):
    _name = 'pharma.country.standard'
    _description = 'Pharmaceutical Country Regulatory Standard'

    name = fields.Char(string='Country/Region Name', required=True)
    code = fields.Char(string='Country Code', required=True, size=2)
    regulatory_body = fields.Char(string='Regulatory Authority')
    
    tier = fields.Selection([
        ('tier1', 'Tier 1 - Direct Route (Innovation Leaders)'),
        ('tier2', 'Tier 2 - ICH Members/Observers'),
        ('tier3', 'Tier 3 - Regional Harmonization Blocs'),
        ('tier4', 'Tier 4 - Reliance Markets'),
    ], string='Standard Tier', required=True)

    def action_generate_workflow(self):
        """Generates the workflow for this country based on its Tier."""
        self.ensure_one()
        Workflow = self.env['pharma.proposal.workflow']
        
        # Check if already exists
        existing = Workflow.search([('country_code', '=', self.code)], limit=1)
        if existing:
            raise UserError(_("A workflow for %s (%s) already exists!") % (self.name, self.code))

        # Create the base workflow (this automatically generates the Universal 5 Gates)
        workflow = Workflow.create({
            'name': f"{self.name} ({self.regulatory_body}) Regulatory Standard",
            'country_code': self.code,
            'standard_tier': self.tier,
            'regulatory_body': self.regulatory_body,
        })

        # Inject Tier-specific logic (Point 3)
        Stage = self.env['pharma.proposal.stage']
        if self.tier == 'tier1':
            workflow.write({'typical_timeline': '6-10 Months', 'ectd_mandatory': True})
            # Insert Advisory Committee before NDA/MAA (between seq 30 and 40)
            Stage.create({'name': 'Advisory Committee Review', 'sequence': 35, 'workflow_id': workflow.id, 'ectd_module': 'none'})
            
        elif self.tier == 'tier2':
            workflow.write({'typical_timeline': '12-18 Months', 'ectd_mandatory': True})
            if self.code == 'CN': # China NMPA specific
                Stage.create({'name': 'Ethnic Sensitivity Data Collection', 'sequence': 35, 'workflow_id': workflow.id, 'ectd_module': 'module5'})
                
        elif self.tier == 'tier3':
            workflow.write({'typical_timeline': 'Regional Joint Assessment', 'name': f"{self.name} Regional Joint Assessment"})
            
        elif self.tier == 'tier4':
            workflow.write({'typical_timeline': '60-90 Days (Abbreviated)', 'ectd_mandatory': False})
            # Add Reliance Proof verification stage
            Stage.create({'name': 'Proof of WLA Reference Approval (FDA/EMA)', 'sequence': 35, 'workflow_id': workflow.id})

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.proposal.workflow',
            'res_id': workflow.id,
            'view_mode': 'form',
        }
