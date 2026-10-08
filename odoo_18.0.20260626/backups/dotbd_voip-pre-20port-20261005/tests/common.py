# -*- coding: utf-8 -*-
from odoo.tests import new_test_user


class DotbdVoipCommon:

    @classmethod
    def _setup_voip(cls):
        cls.user = new_test_user(cls.env, login='voip_agent', name='Voip Agent',
                                 groups='base.group_user')
        cls.other_user = new_test_user(cls.env, login='voip_other', name='Voip Other',
                                       groups='base.group_user')
        cls.manager = new_test_user(cls.env, login='voip_manager', name='Voip Manager',
                                    groups='base.group_user,dotbd_voip.group_voip_manager')
        cls.partner = cls.env['res.partner'].create({
            'name': 'Karim Traders', 'phone': '+880 1711-000111',
        })
        cls.phone = cls.env['dotbd.voip.desk.phone'].create({
            'name': 'Reception GXP1620',
            'host': '192.168.0.132',
            'cti_password': 'secret-pw',
            'user_ids': [(6, 0, cls.user.ids)],
        })
        cls.user.dotbd_voip_call_method = 'desk_phone'
