from odoo.tests import HttpCase, tagged

from .common import GarmentCommon

WAIT_FOR_VIEW = """
    const selector = %r;
    const started = Date.now();
    const timer = setInterval(() => {
        if (document.querySelector('.o_error_dialog')) {
            clearInterval(timer);
            console.error('error dialog: ' + document.querySelector('.o_error_dialog').innerText);
        } else if (document.querySelector(selector)) {
            clearInterval(timer);
            console.log('test successful');
        } else if (Date.now() - started > 25000) {
            clearInterval(timer);
            console.error('view did not render: ' + selector);
        }
    }, 200);
"""


@tagged('post_install', '-at_install')
class TestUi(HttpCase, GarmentCommon):
    """Every garment screen renders in the web client without a JavaScript or server error."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.plan.final_bom_ids.action_generate_bom()

    def _open(self, path, selector):
        self.browser_js(path, WAIT_FOR_VIEW % selector, login='admin', timeout=90)

    def test_planning_screens(self):
        plan = self.plan
        screens = [
            ('/odoo/action-dotbd_garment_planning.action_garment_plan', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_plan?view_type=kanban', '.o_kanban_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_plan?view_type=gantt', '.o_gantt_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_plan/%s' % plan.id, '.o_form_view .o_notebook'),
            ('/odoo/action-dotbd_garment_planning.action_garment_fabric_plan/%s' % plan.fabric_plan_ids.id, '.o_form_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_fabric_plan?view_type=gantt', '.o_gantt_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_dyeing_plan/%s' % plan.dyeing_plan_ids.id, '.o_form_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_dyeing_plan?view_type=gantt', '.o_gantt_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_cutting_plan/%s' % plan.cutting_plan_ids.id, '.o_form_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_final_bom/%s' % plan.final_bom_ids.id, '.o_form_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_tna', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_tna?view_type=gantt', '.o_gantt_view'),
        ]
        for path, selector in screens:
            with self.subTest(path=path):
                self._open(path, selector)

    def test_report_and_config_screens(self):
        screens = [
            ('/odoo/action-dotbd_garment_planning.action_garment_production_planning', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_yarn_requirement?view_type=pivot', '.o_pivot_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_yarn_procurement', '.o_view_controller'),
            ('/odoo/action-dotbd_garment_planning.action_garment_dye_mill_report', '.o_pivot_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_cutting_report?view_type=pivot', '.o_pivot_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_bom_cost', '.o_pivot_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_loss_formula', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_accessory_rule', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_lab_dip', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_tna_template', '.o_list_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_demo_wizard', '.o_dialog .o_form_view'),
            ('/odoo/action-dotbd_garment_planning.action_garment_config_settings', '.o_setting_container'),
            ('/odoo/sales/%s' % self.order.id, '.o_form_view .o_notebook'),
            ('/odoo/action-product.product_template_action/%s' % self.polo.id, '.o_form_view .o_notebook'),
        ]
        for path, selector in screens:
            with self.subTest(path=path):
                self._open(path, selector)

    def test_profitability_dashboard(self):
        action = self.plan.action_view_profitability()
        self.assertEqual(action['res_model'], 'project.update')
        self.browser_js('/odoo/project/%s/project-dashboard' % self.plan.project_id.id,
                        WAIT_FOR_VIEW % '.o_rightpanel', login='admin', timeout=90)

    def test_real_pdf(self):
        """wkhtmltopdf fetches the report assets from the running server, so this lives in the HttpCase."""
        self.plan.final_bom_ids.action_compute_cost()
        Report = self.env['ir.actions.report'].with_context(force_report_rendering=True)
        for xmlid, records in (
            ('dotbd_garment_planning.action_report_garment_order_status', self.plan),
            ('dotbd_garment_planning.action_report_garment_bom_cost', self.plan.final_bom_ids),
        ):
            pdf, _type = Report._render_qweb_pdf(xmlid, records.ids)
            self.assertTrue(pdf.startswith(b'%PDF'), xmlid)

    def test_management_overview(self):
        self.browser_js('/odoo/action-dotbd_garment_planning.action_management_overview', """
            const started = Date.now();
            const timer = setInterval(() => {
                const error = document.querySelector('.o_error_dialog, .gp-dashboard .alert-danger');
                if (error) { clearInterval(timer); console.error(error.innerText); }
                else if (document.querySelectorAll('.gp-chart canvas').length === 6 && document.querySelectorAll('.gp-kpi').length === 6) {
                    clearInterval(timer); console.log('test successful');
                } else if (Date.now()-started > 30000) { clearInterval(timer); console.error('Management overview did not render'); }
            }, 250);
        """, login='admin', timeout=90)

    def test_management_pdf(self):
        pdf, _ = self.env['ir.actions.report'].with_context(force_report_rendering=True)._render_qweb_pdf(
            'dotbd_garment_planning.action_report_management_overview', self.plan.ids,
            data={'filters': {'partner_id': self.customer.id}})
        self.assertTrue(pdf.startswith(b'%PDF'))

    def test_dashboard_sidebar_navigation(self):
        """The sidebar lists the garment screens by category, the search box narrows them,
        and clicking one actually opens that screen."""
        self.browser_js('/odoo/action-dotbd_garment_planning.action_management_overview', """
            const started = Date.now();
            const fail = (message) => { console.error(message); };
            const timer = setInterval(async () => {
                const error = document.querySelector('.o_error_dialog, .gp-dashboard .alert-danger');
                if (error) { clearInterval(timer); return fail(error.innerText); }
                if (Date.now() - started > 30000) { clearInterval(timer); return fail('sidebar did not render'); }
                const groups = document.querySelectorAll('.gp-nav .gp-nav-group');
                const items = document.querySelectorAll('.gp-nav .gp-nav-item');
                if (groups.length < 8 || items.length < 20) { return; }
                clearInterval(timer);
                const menuRow = () => document.querySelector('.o_main_navbar .o_menu_sections');
                const hidden = (el) => !el || getComputedStyle(el).display === 'none';
                // with the sidebar open, Odoo's own menu row is out of the way
                if (!hidden(menuRow())) { return fail('the app menu row is still showing'); }
                // hiding the sidebar must bring the menu row back, never leave the user stranded
                const toggle = [...document.querySelectorAll('.gp-hero button')]
                    .find(b => b.innerText.trim() === 'Hide menu');
                if (!toggle) { return fail('no Hide menu button'); }
                toggle.click();
                await new Promise(r => setTimeout(r, 400));
                if (document.querySelector('.gp-nav')) { return fail('sidebar did not hide'); }
                if (hidden(menuRow())) { return fail('hiding the sidebar left no navigation at all'); }
                [...document.querySelectorAll('.gp-hero button')]
                    .find(b => b.innerText.trim() === 'Show menu').click();
                await new Promise(r => setTimeout(r, 400));
                if (!document.querySelector('.gp-nav')) { return fail('sidebar did not come back'); }
                // the search box narrows the list to matching screens
                const search = document.querySelector('.gp-nav-search input');
                search.value = 'dyeing';
                search.dispatchEvent(new Event('input', { bubbles: true }));
                await new Promise(r => setTimeout(r, 400));
                const shown = [...document.querySelectorAll('.gp-nav .gp-nav-item')];
                if (!shown.length) { return fail('search matched nothing'); }
                if (!shown.every(b => b.innerText.toLowerCase().includes('dyeing'))) {
                    return fail('search left non-matching entries: ' + shown.map(b => b.innerText).join(', '));
                }
                // and clicking a result leaves the dashboard for that screen
                shown[0].click();
                await new Promise(r => setTimeout(r, 2500));
                if (document.querySelector('.gp-dashboard')) { return fail('clicking a sidebar entry did not navigate'); }
                console.log('test successful');
            }, 250);
        """, login='admin', timeout=90)

    def test_dashboard_filters_are_type_to_find(self):
        """The customer / style / season / manager / stage filters are autocomplete fields:
        typing narrows the list and picking one applies that filter."""
        self.browser_js('/odoo/action-dotbd_garment_planning.action_management_overview', """
            const started = Date.now();
            const fail = (message) => { console.error(message); };
            const type = (input, value) => {
                input.value = value;
                input.dispatchEvent(new Event('input', { bubbles: true }));
            };
            const timer = setInterval(async () => {
                const error = document.querySelector('.o_error_dialog, .gp-dashboard .alert-danger');
                if (error) { clearInterval(timer); return fail(error.innerText); }
                if (Date.now() - started > 30000) { clearInterval(timer); return fail('filters did not render'); }
                const picks = document.querySelectorAll('.gp-filters .o-autocomplete--input');
                if (picks.length !== 5) { return; }
                clearInterval(timer);
                const customer = picks[0];
                customer.focus();
                type(customer, 'abc');
                await new Promise(r => setTimeout(r, 900));   // the component debounces
                const shown = [...document.querySelectorAll('.o-autocomplete--dropdown-item')]
                    .map(li => li.innerText.trim()).filter(Boolean);
                if (!shown.length) { return fail('typing showed no suggestions'); }
                const customers = shown.filter(label => label !== 'All');
                if (!customers.length) { return fail('no customer matched "abc"'); }
                if (!customers.every(label => label.toLowerCase().includes('abc'))) {
                    return fail('suggestions were not filtered: ' + customers.join(', '));
                }
                // picking one keeps it in the field
                const wanted = customers[0];
                [...document.querySelectorAll('.o-autocomplete--dropdown-item')]
                    .find(li => li.innerText.trim() === wanted).click();
                await new Promise(r => setTimeout(r, 600));
                if (customer.value !== wanted) {
                    return fail('field shows "' + customer.value + '" instead of "' + wanted + '"');
                }
                console.log('test successful');
            }, 250);
        """, login='admin', timeout=90)


SELECT_BAGS_FLOW = """
    const wait = (test, what) => new Promise((resolve, reject) => {
        const started = Date.now();
        const timer = setInterval(() => {
            const err = document.querySelector('.o_error_dialog');
            if (err) { clearInterval(timer); reject('error dialog: ' + err.innerText.slice(0, 300)); return; }
            let value;
            try { value = test(); } catch (e) { value = null; }
            if (value) { clearInterval(timer); resolve(value); }
            else if (Date.now() - started > 25000) { clearInterval(timer); reject('timed out: ' + what); }
        }, 150);
    });
    const badge = (row) => row.querySelector('td[name=state]').innerText.trim();
    const rows = () => [...document.querySelectorAll('.o_list_view .o_data_row')];
    const inStore = () => rows().find((r) => badge(r) === 'In Store');
    (async () => {
        if (OPEN_FROM_ALLOTMENT) {
            const select = await wait(() => [...document.querySelectorAll('.o_form_view button')].find(
                (b) => b.innerText.trim() === 'Select Bags'), 'Select Bags button');
            select.click();
        }
        const row = await wait(() => document.querySelector('.o_list_view') && inStore(), 'an In Store bag in the list');
        const bagNo = row.querySelector('td[name=bag_no]').innerText.trim();
        const before = rows().filter((r) => badge(r) === 'In Store').length;

        // a click on the row text must NOT open it for typing
        row.querySelector('td[name=bag_no]').click();
        await new Promise((r) => setTimeout(r, 600));
        if (document.querySelector('.o_selected_row')) { throw 'clicking a row opened it for editing'; }
        if (!document.querySelector('.o_list_view')) { throw 'clicking a row left the list'; }

        // tick it, issue it
        inStore().querySelector('.o_list_record_selector input').click();
        const issue = await wait(() => document.querySelector('.o_list_view button[name=action_garment_issue_to_allocation]'), 'Issue button');
        issue.click();
        await wait(() => rows().filter((r) => badge(r) === 'In Store').length === before - 1,
                   'the bag to show Issued to Knitting on screen after pressing Issue');

        // tick it again, take it back
        const issued = rows().find((r) => r.querySelector('td[name=bag_no]').innerText.trim() === bagNo
                                          && badge(r) !== 'In Store' && r.querySelector('td[name=challan_no]').innerText.trim() === 'UI-2');
        issued.querySelector('.o_list_record_selector input').click();
        const back = await wait(() => document.querySelector('.o_list_view button[name=action_garment_take_back]'), 'Take Back button');
        back.click();
        await wait(() => rows().filter((r) => badge(r) === 'In Store').length === before,
                   'the bag to show In Store again on screen after Take Back');
        console.log('test successful');
    })().catch((error) => console.error('select bags flow: ' + error));
"""


@tagged('post_install', '-at_install')
class TestUiSelectBags(HttpCase, GarmentCommon):
    """The Select Bags screen, driven the way the storekeeper drives it: tick a bag, press a button."""

    def test_tick_issue_and_take_back_show_on_screen(self):
        _order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        fabric = plan.fabric_plan_ids
        fabric.write({'is_subcontracted': True, 'knitter_id': self.knitter.id})
        receipts = self.env['stock.picking']
        picking_type = self.env['stock.picking.type'].search(
            [('code', '=', 'incoming'), ('company_id', '=', self.company.id)], limit=1)
        Bag = self.env['garment.yarn.bag']
        for challan in ('UI-1', 'UI-2'):
            receipt = self.env['stock.picking'].create({
                'picking_type_id': picking_type.id, 'partner_id': self.yarn_vendor.id,
                'location_id': picking_type.default_location_src_id.id,
                'location_dest_id': picking_type.default_location_dest_id.id,
                'garment_challan_no': challan})
            receipts |= receipt
            for number in range(2):
                Bag.create({'fabric_plan_id': fabric.id, 'product_id': self.cotton.id,
                            'bag_no': str(Bag._garment_next_bag_number(fabric, self.cotton)).zfill(3),
                            'picking_id': receipt.id, 'standard_kg': 25.0})
        allocation = self.env['garment.yarn.allocation'].browse(fabric.action_create_allocation()['res_id'])
        first = fabric.bag_ids.filtered(lambda b: b.challan_no == 'UI-1')
        first.with_context(garment_issue_allocation_id=allocation.id).action_garment_issue_to_allocation()
        allocation.action_issue()
        self.assertEqual(allocation.bag_count, 2)

        allotment_url = f'/odoo/action-dotbd_garment_planning.action_garment_yarn_allocation/{allocation.id}'
        # 1. the normal way in: the allotment, then its Select Bags button
        self.browser_js(allotment_url, "const OPEN_FROM_ALLOTMENT = true;" + SELECT_BAGS_FLOW,
                        login='admin', timeout=120)
        allocation.invalidate_recordset()
        self.assertEqual(allocation.bag_count, 2, "issued one on screen, took it back: two again")
        # 2. the way a browser reload comes in: straight to the Select Bags address. The screen has to
        #    be the same screen, for the same allotment, and the buttons have to work.
        self.browser_js(allotment_url + '/action-dotbd_garment_planning.action_garment_yarn_bag_select',
                        "const OPEN_FROM_ALLOTMENT = false;" + SELECT_BAGS_FLOW,
                        login='admin', timeout=120)
        allocation.invalidate_recordset()
        self.assertEqual(allocation.bag_count, 2, "and the same after a reload")
        self.assertEqual(set(fabric.bag_ids.filtered(lambda b: b.challan_no == 'UI-2').mapped('state')),
                         {'received'})
