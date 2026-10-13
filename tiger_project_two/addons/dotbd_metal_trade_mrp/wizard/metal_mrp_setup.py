from markupsafe import Markup

from odoo import Command, api, fields, models

# (key, name, like) — "like" finds a form the database already has under a close name
FORMS = [
    ('mother', 'Mother Coil', ('mother',)),
    ('leftover', 'Leftover Coil', ('leftover',)),
    ('coil', 'Coil', ('coil',)),
    ('piece', 'Piece', ('piece', 'pcs', 'pis')),
    ('length', 'Length-wise Piece', ('length',)),
    ('crate', 'Crate', ('crate',)),
]
WORKCENTERS = [
    ('weigh', 'Crane & Weighing Scale', 'WEIGH'),
    ('slitting', 'Slitting Line', 'SLIT'),
    ('ctl', 'Piece Cutting Machine', 'CTL'),
    ('packing', 'Packing / Crating', 'PACK'),
]
# what an hour of a work centre costs: (wizard field, label)
COSTS = [
    ('cost_labour', 'Labour'), ('cost_machine', 'Machine'), ('cost_electricity', 'Electricity'),
    ('cost_generator', 'Generator'), ('cost_fuel', 'Fuel'), ('cost_water', 'Water'), ('cost_gas', 'Gas'),
]
# name, main work centre, input form, output form, what it is, steps (name, work centre), options
KINDS = [
    ('Mother Coil → Pieces', 'ctl', 'mother', 'piece',
     'The mother coil is weighed on the crane scale, then cut into pieces of a standard length',
     [('Weigh the mother coil', 'weigh'), ('Cut the pieces', 'ctl')], {'weigh_input': True, 'sizes': True}),
    ('Mother Coil → Coils', 'slitting', 'mother', 'coil',
     'The mother coil is weighed, slit into small coils; each coil and the leftover are weighed and stored',
     [('Weigh the mother coil', 'weigh'), ('Slit into coils', 'slitting'), ('Weigh the coils and the leftover', 'weigh')],
     {'weigh_input': True}),
    ('Coil → Pieces', 'ctl', 'coil', 'piece', 'A coil cut into pieces of a standard length',
     [('Cut the pieces', 'ctl')], {'sizes': True}),
    ('Pieces → Crate', 'packing', 'piece', 'crate', '12 pieces go into a crate; every crate is weighed',
     [('Pack the crates', 'packing'), ('Weigh the crates', 'weigh')], {'pieces_per_output': 12.0}),
]
SIZES = ['2440 x 1220', '3050 x 1220', '3600 x 1240']


class MetalMrpSetup(models.TransientModel):
    """One click: everything coil cutting needs in Manufacturing. Pressing it again only adds what is missing."""
    _name = 'metal.mrp.setup'
    _description = 'Set Up Manufacturing for Cutting'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    hourly_cost = fields.Float('Machine Cost per Hour', help="Put on the new work centres; 0 = time is not costed. "
                                                             "Each work centre can be changed afterwards.")
    # per hour, for the new work centres; every line can be changed (or counted per kg) on the work centre
    cost_labour = fields.Float('Labour per Hour')
    cost_machine = fields.Float('Machine per Hour')
    cost_electricity = fields.Float('Electricity per Hour')
    cost_generator = fields.Float('Generator per Hour')
    cost_fuel = fields.Float('Fuel per Hour')
    cost_water = fields.Float('Water per Hour')
    cost_gas = fields.Float('Gas per Hour')
    shop_floor_available = fields.Boolean(compute='_compute_shop_floor')
    shop_floor_installed = fields.Boolean(compute='_compute_shop_floor')
    install_shop_floor = fields.Boolean('Install Shop Floor (Enterprise)', default=True)
    hide_factory = fields.Boolean('Hide the old Factory menus', default=True,
                                  help="Finished processing orders stay readable from Inventory reports.")
    result = fields.Html(readonly=True)

    @api.depends('company_id')
    def _compute_shop_floor(self):
        module = self.env['ir.module.module'].sudo().search([('name', '=', 'mrp_workorder')], limit=1)
        for wizard in self:
            wizard.shop_floor_available = bool(module)
            wizard.shop_floor_installed = module.state == 'installed'

    # ------------------------------------------------------------------ pieces of the setup

    def _setup_settings(self, done):
        """Work Orders, By-Products and Unlock Manufacturing Orders, as ticking them in Settings does."""
        base = self.env.ref('base.group_user')
        wanted = [('mrp.group_mrp_routings', self.env._('Work Orders')),
                  ('mrp.group_mrp_byproducts', self.env._('By-Products')),
                  ('mrp.group_unlocked_by_default', self.env._('Unlock Manufacturing Orders'))]
        for xmlid, label in wanted:
            group = self.env.ref(xmlid)
            if group not in base.implied_ids:
                base.sudo().write({'implied_ids': [Command.link(group.id)]})
                done.append(self.env._('Setting switched on: %s', label))
        # the menus Settings shows with Work Orders
        for xmlid in ('mrp.menu_mrp_workorder_todo', 'mrp.menu_view_resource_search_mrp',
                      'mrp.mrp_workorder_menu_planning', 'mrp.menu_mrp_routing_action'):
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu and not menu.active:
                menu.sudo().active = True

    def _setup_forms(self, done):
        Uom = self.env['uom.uom'].sudo()
        unit = self.env.ref('uom.product_uom_unit')
        known = {'mother': 'dotbd_metal_trade.uom_mother_coil', 'coil': 'dotbd_metal_trade.uom_coil',
                 'piece': 'dotbd_metal_trade.uom_piece', 'crate': 'dotbd_metal_trade.uom_crate'}
        forms = {}
        for key, name, like in FORMS:
            form = self.env.ref(known[key], raise_if_not_found=False) if key in known else Uom
            if not form:
                form = Uom.search([('name', '=ilike', name)], limit=1)
            if not form and key in ('leftover', 'length'):
                form = Uom.search([('name', 'ilike', like[0])], limit=1)
            if not form:
                form = Uom.create({'name': name, 'relative_factor': 1.0, 'relative_uom_id': unit.id})
                done.append(self.env._('Form created: %s', name))
            forms[key] = form
        return forms

    def _setup_workcenters(self, done):
        Workcenter = self.env['mrp.workcenter'].sudo()
        centres = {}
        for key, name, code in WORKCENTERS:
            centre = Workcenter.search([('code', '=', code), ('company_id', '=', self.company_id.id)], limit=1) or \
                Workcenter.search([('name', '=ilike', name), ('company_id', '=', self.company_id.id)], limit=1)
            if not centre:
                centre = Workcenter.create({'name': name, 'code': code, 'company_id': self.company_id.id})
                done.append(self.env._('Work centre created: %s', name))
            if not centre.mt_cost_ids:
                # the seven running costs, ready to be filled in; the machine line takes the old single rate
                self.env['metal.workcenter.cost'].sudo().create([{
                    'workcenter_id': centre.id, 'sequence': (index + 1) * 10, 'name': label, 'basis': 'hour',
                    'amount': self[field] or (self.hourly_cost or centre.costs_hour if field == 'cost_machine' else 0.0),
                } for index, (field, label) in enumerate(COSTS)])
                done.append(self.env._('Running costs prepared on %s (labour, machine, electricity, generator, fuel, water, gas)',
                                       centre.name))
            centres[key] = centre
        return centres

    def _setup_sizes(self, done):
        Size = self.env['metal.cut.size'].sudo()
        if Size.with_context(active_test=False).search_count([]):
            return Size.search([])
        sizes = Size.create([{'name': name, 'sequence': (index + 1) * 10} for index, name in enumerate(SIZES)])
        done.append(self.env._('Standard sizes created: %s (change them under Configuration → Standard Sizes)',
                               ', '.join(SIZES)))
        return sizes

    def _setup_kinds(self, forms, centres, sizes, done):
        Kind = self.env['metal.cut.kind'].sudo()
        for index, (name, centre, source, output, note, steps, options) in enumerate(KINDS):
            kind = Kind.with_context(active_test=False).search([
                ('name', '=', name), ('company_id', 'in', [False, self.company_id.id])], limit=1)
            step_vals = [Command.create({'sequence': (i + 1) * 10, 'name': step, 'workcenter_id': centres[where].id})
                         for i, (step, where) in enumerate(steps)]
            if kind:
                if not kind.step_ids:  # a kind made before steps existed gets its steps
                    kind.write({'step_ids': step_vals, 'weigh_input': options.get('weigh_input', False),
                                'pieces_per_output': kind.pieces_per_output or options.get('pieces_per_output', 0.0)})
                    done.append(self.env._('Steps added to the kind of cut: %s', name))
                continue
            Kind.create({'name': name, 'sequence': (index + 1) * 10, 'company_id': self.company_id.id,
                         'workcenter_id': centres[centre].id, 'input_form_id': forms[source].id,
                         'output_form_id': forms[output].id, 'note': note, 'step_ids': step_vals,
                         'weigh_input': options.get('weigh_input', False),
                         'pieces_per_output': options.get('pieces_per_output', 0.0),
                         'size_ids': [Command.set(sizes.ids)] if options.get('sizes') else False})
            done.append(self.env._('Kind of cut created: %s', name))

    def _setup_access(self, done):
        """Whoever cut coils in the old Factory gets Manufacturing user rights."""
        processors = self.env.ref('dotbd_metal_trade.group_process_user', raise_if_not_found=False)
        mrp_user = self.env.ref('mrp.group_mrp_user')
        users = processors.sudo().user_ids.filtered(lambda u: not u.share and mrp_user not in u.group_ids) \
            if processors else self.env['res.users']
        if users:
            mrp_user.sudo().write({'user_ids': [Command.link(user.id) for user in users]})
            done.append(self.env._('Manufacturing access given to %s user(s) who cut coils', len(users)))

    def _setup_menus(self, done):
        if not self.hide_factory:
            return
        hidden = False
        for xmlid in ('dotbd_metal_trade.menu_factory_root',):
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu and menu.active:
                menu.sudo().active = False
                hidden = True
        for menu in self.env['ir.ui.menu'].sudo().search([('action', '!=', False)]):
            if menu.active and menu.action._name == 'ir.actions.act_window' and \
                    menu.action.res_model == 'metal.process.order':
                menu.active = False
                hidden = True
        if hidden:
            done.append(self.env._('Old Factory menus hidden (cutting is now under Manufacturing)'))

    def action_setup(self):
        self.ensure_one()
        done = []
        self._setup_settings(done)
        forms = self._setup_forms(done)
        centres = self._setup_workcenters(done)
        self._setup_kinds(forms, centres, self._setup_sizes(done), done)
        self._setup_access(done)
        self._setup_menus(done)
        install = self.install_shop_floor and self.shop_floor_available and not self.shop_floor_installed
        if install:
            done.append(self.env._('Shop Floor is being installed'))
        items = Markup('').join(Markup('<li>%s</li>') % line for line in done)
        self.result = Markup('<p><b>%s</b></p><ul>%s</ul>') % (
            self.env._('Manufacturing is ready for cutting.') if done else
            self.env._('Everything was already set up. Nothing changed.'), items)
        if install:
            self.env['ir.module.module'].sudo().search([('name', '=', 'mrp_workorder')]).button_immediate_install()
            return {'type': 'ir.actions.client', 'tag': 'reload'}
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(False, 'form')], 'target': 'new'}
