from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import re

class CrmLead(models.Model):
    _inherit = 'crm.lead'

    allow_duplicate = fields.Boolean(
        string="Allow Duplicate Opportunity", 
        default=False, 
        help="Check this box to bypass the duplicate prevention check."
    )

    def _clean_phone_number(self, phone):
        """Removes all non-digit characters from the phone number."""
        if not phone:
            return None
        return re.sub(r'[^\d]', '', phone)

    def _check_existing_opportunity(self, partner_id=None, phone=None, mobile=None, exclude_id=None):
        """
        Checks for existing leads/opportunities with matching partner or phone.
        Uses a 'Search Broad, Filter Strict' approach to handle formatting differences.
        """
        base_domain = [
            ('active', '=', True),
            ('stage_id.is_won', '=', False),
        ]
        
        if exclude_id:
            base_domain.append(('id', '!=', exclude_id))
        
        # 1. Prepare search terms (Cleaned)
        clean_phone = self._clean_phone_number(phone)
        clean_mobile = self._clean_phone_number(mobile)
            
        # 2. Broad Search Domain
        # If we have phone numbers, search for the last 6 digits to cast a wide net
        # This catches '+880 123' when searching for '880123'
        phone_domains = []
        if clean_phone and len(clean_phone) >= 6:
            suffix = clean_phone[-6:]
            phone_domains.append(('phone', 'ilike', suffix))
            phone_domains.append(('mobile', 'ilike', suffix))
            phone_domains.append(('partner_id.phone', 'ilike', suffix))
            phone_domains.append(('partner_id.mobile', 'ilike', suffix))

        if clean_mobile and len(clean_mobile) >= 6:
            suffix = clean_mobile[-6:]
            phone_domains.append(('phone', 'ilike', suffix))
            phone_domains.append(('mobile', 'ilike', suffix))
            phone_domains.append(('partner_id.phone', 'ilike', suffix))
            phone_domains.append(('partner_id.mobile', 'ilike', suffix))
            
        # Combine with OR logic for phone fields
        search_domain = base_domain[:]
        
        if partner_id:
             # Match Partner ID directly OR fuzzy phone match
             if phone_domains:
                 search_domain.extend(['|', ('partner_id', '=', partner_id), '|'] * (len(phone_domains) - 1) + phone_domains)
             else:
                 search_domain.append(('partner_id', '=', partner_id))
        elif phone_domains:
             search_domain.extend(['|'] * (len(phone_domains) - 1) + phone_domains)
        else:
             # partial info, nothing to search
             return self.env['crm.lead']

        # 3. Fetch Candidates
        candidates = self.search(search_domain)
        
        # 4. Strict Python Filtering
        # We must verify the candidates because 'ilike last 6 digits' is loose.
        # We compare the FULL cleaned numbers.
        
        for candidate in candidates:
            # Check Partner
            if partner_id and candidate.partner_id.id == partner_id:
                return candidate
            
            # Check Phone/Mobile match
            cand_phone_clean = self._clean_phone_number(candidate.phone)
            cand_mobile_clean = self._clean_phone_number(candidate.mobile)
            
            # Use 'in' check for flexibility (e.g. input '123' matches '0123')
            # But strict '==' is safer for full numbers. Let's use '==' on robustly cleaned data OR loose check?
            # User complained "Same number" not blocked. 
            # If input is '88017...' and DB is '017...', they are different strings.
            # Ideally assume right-to-left match?
            # For now, let's look for exact match of cleaned strings or 'endswith' logic.
            
            # Check Input Phone vs Candidate fields
            if clean_phone:
                if (cand_phone_clean and (clean_phone in cand_phone_clean or cand_phone_clean in clean_phone)) or \
                   (cand_mobile_clean and (clean_phone in cand_mobile_clean or cand_mobile_clean in clean_phone)):
                    return candidate

            # Check Input Mobile vs Candidate fields
            if clean_mobile:
                 if (cand_phone_clean and (clean_mobile in cand_phone_clean or cand_phone_clean in clean_mobile)) or \
                   (cand_mobile_clean and (clean_mobile in cand_mobile_clean or cand_mobile_clean in clean_mobile)):
                    return candidate
                    
            # Check Partner Phone fields of candidate
            if candidate.partner_id:
                part_phone = self._clean_phone_number(candidate.partner_id.phone)
                part_mobile = self._clean_phone_number(candidate.partner_id.mobile)
                
                if clean_phone:
                     if (part_phone and (clean_phone in part_phone or part_phone in clean_phone)) or \
                        (part_mobile and (clean_phone in part_mobile or part_mobile in clean_phone)):
                         return candidate
                if clean_mobile:
                     if (part_phone and (clean_mobile in part_phone or part_phone in clean_mobile)) or \
                        (part_mobile and (clean_mobile in part_mobile or part_mobile in clean_mobile)):
                         return candidate

        return self.env['crm.lead']

    def _raise_duplicate_warning(self, existing_opp):
        contact_info = existing_opp.partner_id.name if existing_opp.partner_id else existing_opp.contact_name or 'Unknown Contact'
        phone_info = existing_opp.phone or existing_opp.mobile or (existing_opp.partner_id.phone if existing_opp.partner_id else None) or (existing_opp.partner_id.mobile if existing_opp.partner_id else None)
        
        raise ValidationError(_(
            "⚠️ DUPLICATE DETECTED!\n\n"
            "A record already exists for this contact/phone:\n\n"
            "📋 Record: %s\n"
            "👤 Contact: %s\n"
            "📞 Phone: %s\n\n"
            "To Create Anyway:\n"
            "1. Close this error.\n"
            "2. Enable 'Allow Duplicate Opportunity' toggle.\n"
            "3. Click Add/Save again."
        ) % (existing_opp.name, contact_info, phone_info or 'N/A'))

    @api.model
    def create(self, vals):
        # Allow checking both Leads and Opportunities, unless allow_duplicate is set
        if not vals.get('allow_duplicate'):
            existing_opp = self._check_existing_opportunity(
                partner_id=vals.get('partner_id'),
                phone=vals.get('phone'),
                mobile=vals.get('mobile')
            )
            if existing_opp:
                self._raise_duplicate_warning(existing_opp)
        
        return super(CrmLead, self).create(vals)

    def write(self, vals):
        if not vals.get('allow_duplicate'): 
            for record in self:
                if record.allow_duplicate:
                    continue

                # Only check if relevant fields are changing
                if 'partner_id' in vals or 'phone' in vals or 'mobile' in vals:
                    existing_opp = self._check_existing_opportunity(
                        partner_id=vals.get('partner_id') or record.partner_id.id,
                        phone=vals.get('phone') or record.phone,
                        mobile=vals.get('mobile') or record.mobile,
                        exclude_id=record.id
                    )
                    
                    if existing_opp:
                        self._raise_duplicate_warning(existing_opp)
        
        return super(CrmLead, self).write(vals)

    def action_check_duplicates(self):
        self.ensure_one()
        existing_opp = self._check_existing_opportunity(
            partner_id=self.partner_id.id,
            phone=self.phone,
            mobile=self.mobile,
            exclude_id=self.id
        )
        
        if existing_opp:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Duplicate Found!"),
                    'message': _("Existing Record: %s for %s") % (existing_opp.name, existing_opp.contact_name or existing_opp.partner_id.name),
                    'type': 'warning',
                    'sticky': True,
                    'links': [{
                        'label': 'View Record',
                        'url': f'/web#id={existing_opp.id}&model=crm.lead&view_type=form'
                    }]
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Clean"),
                    'message': _("No duplicate opportunities found."),
                    'type': 'success',
                    'sticky': False,
                }
            }