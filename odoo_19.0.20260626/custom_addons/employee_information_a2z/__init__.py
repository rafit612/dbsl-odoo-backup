# -*- coding: utf-8 -*-
from . import models
from . import report
from . import wizard


def post_init_hook(env):
    """Every withdrawal made before purposes existed was a commission payout —
    the system could not do anything else — so they are labelled as one
    instead of piling up under "Purpose not set". Plain SQL, and only where
    the purpose is still empty: no record is re-labelled twice and no tracking
    message is posted on hundreds of old records.
    """
    purpose = env.ref('employee_information_a2z.withdrawal_purpose_commission',
                      raise_if_not_found=False)
    if not purpose:
        return
    env.cr.execute("""
        UPDATE commission_withdrawal
           SET withdrawal_purpose_id = %s
         WHERE withdrawal_purpose_id IS NULL
    """, (purpose.id,))
