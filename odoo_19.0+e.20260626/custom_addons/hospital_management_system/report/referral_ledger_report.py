from odoo import models, api, fields

class ReportReferralLedger(models.AbstractModel):
    _name = 'report.hospital_management_system.report_referral_ledger'
    _description = 'Referral Ledger Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['hospital.referral.code'].browse(docids)
        
        report_data = []
        
        for doc in docs:
            ledger_lines = []
            
            # 1. Add Rewards (Credit)
            for reward in doc.reward_history_ids:
                ledger_lines.append({
                    'date': reward.date_created,
                    'description': f"Reward: {reward.service_name or 'Service'} - {reward.customer_name or 'Customer'}",
                    'debit': 0.0,
                    'credit': reward.referrer_reward,
                    'type': 'reward',
                    'ref': reward.booking_id.name if reward.booking_id else ''
                })
                
            # 2. Add Withdrawals (Debit)
            for withdrawal in doc.withdrawal_history_ids:
                # Assuming 'processed_date' is the date field, using 'create_date' as fallback
                date_val = withdrawal.processed_date or withdrawal.create_date
                ledger_lines.append({
                    'date': date_val,
                    'description': f"Withdrawal ({dict(withdrawal._fields['withdrawal_method'].selection).get(withdrawal.withdrawal_method, withdrawal.withdrawal_method)})",
                    'debit': withdrawal.withdrawal_amount,
                    'credit': 0.0,
                    'type': 'withdrawal',
                    'ref': ''
                })
            
            # 3. Sort by Date
            ledger_lines.sort(key=lambda x: x['date'] or fields.Datetime.now())
            
            # 4. Calculate Running Balance
            balance = 0.0
            for line in ledger_lines:
                balance += line['credit'] - line['debit']
                line['balance'] = balance
            
            report_data.append({
                'doc': doc,
                'lines': ledger_lines,
                'final_balance': balance
            })

        return {
            'doc_ids': docids,
            'doc_model': 'hospital.referral.code',
            'docs': docs,
            'report_data': report_data,
        }
