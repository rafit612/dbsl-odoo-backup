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

    def _check_existing_opportunity(self, partner_id=None, phone=None, exclude_id=None):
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

        # 2. Broad Search Domain
        # If we have a phone number, search for the last 6 digits to cast a wide net
        # This catches '+880 123' when searching for '880123'
        phone_domains = []
        if clean_phone and len(clean_phone) >= 6:
            suffix = clean_phone[-6:]
            phone_domains.append(('phone', 'ilike', suffix))
            phone_domains.append(('partner_id.phone', 'ilike', suffix))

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

            # Check Phone match
            cand_phone_clean = self._clean_phone_number(candidate.phone)

            # Use 'in' check for flexibility (e.g. input '123' matches '0123')
            if clean_phone and cand_phone_clean and \
               (clean_phone in cand_phone_clean or cand_phone_clean in clean_phone):
                return candidate

            # Check Partner Phone field of candidate
            if candidate.partner_id and clean_phone:
                part_phone = self._clean_phone_number(candidate.partner_id.phone)
                if part_phone and (clean_phone in part_phone or part_phone in clean_phone):
                    return candidate

        return self.env['crm.lead']

    def _raise_duplicate_warning(self, existing_opp):
        contact_info = existing_opp.partner_id.name if existing_opp.partner_id else existing_opp.contact_name or 'Unknown Contact'
        phone_info = existing_opp.phone or (existing_opp.partner_id.phone if existing_opp.partner_id else None)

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

    @api.model_create_multi
    def create(self, vals_list):
        # Allow checking both Leads and Opportunities, unless allow_duplicate is set
        for vals in vals_list:
            if not vals.get('allow_duplicate'):
                existing_opp = self._check_existing_opportunity(
                    partner_id=vals.get('partner_id'),
                    phone=vals.get('phone'),
                )
                if existing_opp:
                    self._raise_duplicate_warning(existing_opp)

        return super(CrmLead, self).create(vals_list)

    def write(self, vals):
        if not vals.get('allow_duplicate'):
            for record in self:
                if record.allow_duplicate:
                    continue

                # Only check if relevant fields are changing
                if 'partner_id' in vals or 'phone' in vals:
                    existing_opp = self._check_existing_opportunity(
                        partner_id=vals.get('partner_id') or record.partner_id.id,
                        phone=vals.get('phone') or record.phone,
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
