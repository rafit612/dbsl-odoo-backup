"""Screenshots of the 27 October requirements, marked like before, on garment_t69d (port 8179)."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright
from annotate import annotate

BASE = 'http://localhost:8179'
OUT = os.path.expanduser('~/Downloads/Garment_Enhancements_27_October')
os.makedirs(OUT, exist_ok=True)
SO, PLAN, FB, MO, PACK, FABRIC_NEW, FABRIC_BAGS, PO, SESSION = 8, 9, 7, 70, 3, 1, 2, 26, 8


def box(page, selector, last=False):
    loc = page.locator(selector)
    loc = loc.last if last else loc.first
    return loc.bounding_box() if loc.count() else None


def union(*boxes):
    boxes = [b for b in boxes if b]
    x0 = min(b['x'] for b in boxes); y0 = min(b['y'] for b in boxes)
    x1 = max(b['x'] + b['width'] for b in boxes); y1 = max(b['y'] + b['height'] for b in boxes)
    return {'x': x0, 'y': y0, 'width': x1 - x0, 'height': y1 - y0}


def go(page, path, wait='.o_form_view'):
    page.goto(BASE + path)
    page.wait_for_selector(wait, timeout=30000)
    page.wait_for_timeout(1500)


def tab(page, name):
    page.locator(f'.o_notebook a.nav-link:text-is("{name}")').first.click()
    page.wait_for_timeout(900)


def shot(page, name, title, marks, full=False):
    path = os.path.join(OUT, name)
    page.screenshot(path=path, full_page=full)
    annotate(path, title, marks)
    print('saved', name)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    page = ctx.new_page()
    page.goto(BASE + '/web/login')
    page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('button[type=submit]'); page.wait_for_url('**/odoo**')

    # 1. PO #
    go(page, f'/odoo/action-sale.action_orders/{SO}')
    tab(page, 'Export')
    shot(page, '01_PO_number.png', '1. "Export Reference" is now "PO #"', [
        (union(box(page, 'label[for=export_reference]'), box(page, '.o_field_widget[name=export_reference]')), 'PO #')])

    # 8 and 14. Total quantity and rejected pieces on the order
    tab(page, 'Order Lines')
    page.locator('div[name=garment_total_qty]').evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(600)
    shot(page, '02_Total_Quantity_and_Rejected.png',
         'Total Garment Quantity under the lines; 100 pcs rejected at final inspection on one line', [
             (box(page, 'div[name=garment_total_qty]'), 'Total Garment Quantity'),
             (box(page, '.o_field_widget[name=order_line] td[name=garment_rejected_qty]:not(:empty)'), 'Rejected at final inspection')])

    # delivery reduced
    page.locator('button[name=action_view_delivery]').first.click()
    page.wait_for_timeout(2000)
    if page.locator('.o_list_view').count():
        page.locator('.o_data_row:has-text("Ready"), .o_data_row:has-text("Waiting")').first.click()
        page.wait_for_timeout(1500)
    page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(800)
    note = page.locator('.o-mail-Message:has-text("rejected at inspection")').first
    shot(page, '03_Delivery_without_rejected.png', 'The open delivery no longer waits for the 100 rejected pieces', [
        (box(page, '.o_notebook .o_data_row:has-text("(Black, L)")'), 'Ordered 300: 200 left to deliver, the 100 rejected are not waiting'),
        (note.bounding_box() if note.count() else None, 'Why, in the chatter')])

    # 2 and 3. Stage order
    go(page, f'/odoo/action-dotbd_garment_planning.action_garment_plan/{PLAN}')
    shot(page, '04_Stage_order.png', '2-3. Stages in working order - Packing before Delivery', [
        (box(page, 'div[name=stage_strip]'), 'T&A, Yarn, Grey Fabric, Dyeing, Cutting, Embroidery, Final BOM, Production, Finished Goods, Packing, Delivery')])

    # 4 and 7. Final BOM per dozen, Excel
    go(page, f'/odoo/action-dotbd_garment_planning.action_garment_final_bom/{FB}')
    tab(page, 'BOM Lines')
    page.locator('.o_field_widget[name=bom_line_ids] thead').evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(600)
    shot(page, '05_BOM_per_dozen.png', '4. Final BOM: Per Piece and Per Dozen (no more "per 100 pieces")', [
        (box(page, '.o_field_widget[name=bom_line_ids] th[data-name=garment_qty_per_dozen]'), 'Per Dozen'),
        (box(page, '.o_field_widget[name=bom_line_ids] th[data-name=garment_qty_per_piece]'), '')])
    page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(400)
    with page.expect_download() as dl:
        page.locator('button[name=action_export_excel]').first.click()
    dl.value.save_as(os.path.join(OUT, 'Final BOM GFB-2026-0007.xlsx'))
    shot(page, '06_Final_BOM_Excel.png', '7. Final BOM in Excel - one click', [
        (box(page, 'button[name=action_export_excel]'), 'Excel: BOM per piece / dozen / order + cost structure')])

    # 5. Remarks on the inspections
    go(page, f'/odoo/action-mrp.mrp_production_action/{MO}')
    page.locator('button[name=action_garment_quality_checks]').first.click()
    page.wait_for_selector('.o_list_view'); page.wait_for_timeout(1500)
    shot(page, '08_Quality_Remarks_list.png', '5. Remarks column on the quality inspections', [
        (box(page, 'th[data-name=additional_note]'), 'Remarks'),
        (box(page, '.o_data_row.text-danger, .o_data_row:has-text("repacked")'), '')])
    page.locator('.o_data_row:has-text("repacked")').first.locator('td[name=title]').click()
    page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1200)
    shot(page, '09_Quality_Remarks_form.png', '5. "Notes" renamed to "Remarks"; Print > Quality Inspection Report', [
        (union(box(page, 'a.nav-link:text-is("Remarks")'), box(page, '.o_field_widget[name=additional_note]')), 'Remarks')])

    # 6. Ratio by colour, ready to pack
    go(page, f'/odoo/action-dotbd_garment_planning.action_garment_packing_plan/{PACK}')
    shot(page, '10_Ready_to_Pack.png', '13. Ready to Pack: produced garments in the store, not in a carton yet', [
        (union(box(page, 'label[for=qty_ready]'), box(page, '.o_field_widget[name=qty_ready]')), 'Ready to Pack')])
    tab(page, 'Carton Ratio')
    page.locator('.o_field_widget[name=ratio_mix]').evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(600)
    shot(page, '11_Ratio_one_colour_per_carton.png', '6. Ratio: one colour per carton - Black 24 pcs, Red 24 pcs', [
        (union(box(page, '.o_field_widget[name=ratio_mix]'), box(page, '.o_field_widget[name=ratio_summary]')), ''),
        (box(page, '.o_field_widget[name=ratio_line_ids] tfoot'), 'Black 4+8+8+4 = 24, Red 4+8+8+4 = 24: one carton each')])
    page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(300)
    page.locator('button[name=action_generate_cartons]').first.click()
    page.wait_for_selector('.o_notification'); page.wait_for_timeout(1500)
    page.reload(); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500)
    tab(page, 'Cartons')
    page.locator('.o_notebook').first.evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(600)
    shot(page, '12_Cartons_24_each.png', '6. Every ratio carton holds 24 pieces of one colour', [
        (box(page, '.o_field_widget[name=carton_ids] .o_list_table'), '')])

    # carton-wise PDF, first page as an image
    pdf = os.path.join(OUT, 'Carton-wise PL-2026-0003.pdf')
    resp = page.request.get(BASE + f'/report/pdf/dotbd_garment_planning.report_gp_packing_cartons/{PACK}')
    open(pdf, 'wb').write(resp.body())
    subprocess.run(['pdftoppm', '-png', '-r', '80', '-f', '1', '-l', '1', pdf, os.path.join(OUT, '13_Carton_wise_PDF')], check=True)
    os.rename(os.path.join(OUT, '13_Carton_wise_PDF-1.png'), os.path.join(OUT, '13_Carton_wise_PDF.png'))
    print('saved 13_Carton_wise_PDF.png')

    # 9. Subcontract knitting warning
    go(page, f'/odoo/action-dotbd_garment_planning.action_garment_fabric_plan/{FABRIC_NEW}')
    page.locator('.o_field_widget[name=is_subcontracted] input').first.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.locator('.o_field_widget[name=is_subcontracted] input').first.click()
    page.wait_for_selector('.modal'); page.wait_for_timeout(1000)
    shot(page, '14_Knitting_warning.png', '9. Subcontract Knitting is ticked by default; unticking it warns', [
        (box(page, '.modal-content'), 'Warning: knitting in house')])
    page.locator('.modal-footer button').first.click(); page.wait_for_timeout(500)
    page.locator('.o_form_button_cancel').first.click() if page.locator('.o_form_button_cancel').count() else None
    page.wait_for_timeout(600)

    # 10. Bags on the yarn PO
    go(page, f'/odoo/action-purchase.purchase_form_action/{PO}')
    shot(page, '15_Yarn_PO_bags.png', '10. No. of Bags on the yarn purchase order (kg / bag size, rounded up)', [
        (box(page, '.o_field_widget[name=order_line] th[data-name=garment_bags]'), 'No. of Bags')])

    # 11. Set actual KG on many bags
    go(page, f'/odoo/action-dotbd_garment_planning.action_garment_fabric_plan/{FABRIC_BAGS}')
    tab(page, 'Bag Register')
    page.locator('button[name=action_bulk_bags]').first.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(500)
    shot(page, '16_Bag_Register_button.png', '11. Bag Register: Set Actual KG on Many Bags', [
        (box(page, 'button[name=action_bulk_bags]'), 'New button')])
    page.locator('button[name=action_bulk_bags]').first.click()
    page.wait_for_selector('.modal .o_field_widget[name=line_ids]'); page.wait_for_timeout(1200)
    page.locator('.modal .o_field_widget[name=value] input').first.fill('24.85')
    page.wait_for_timeout(500)
    shot(page, '17_Set_values_dialog.png', '11-12. Select All or some bags, type the value once, Apply to Selected', [
        (box(page, '.modal button[name=action_select_all]'), 'Select All / Clear'),
        (box(page, '.modal .o_field_widget[name=value]'), 'One value'),
        (box(page, '.modal button[name=action_apply]'), 'Apply to Selected')])
    page.locator('.modal button[name=action_apply]').first.click()
    page.wait_for_timeout(2000)
    page.locator('.o_field_widget[name=bag_ids]').first.evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(600)
    shot(page, '18_Bags_filled.png', '11. Actual KG filled on every selected bag (each can still be changed)', [
        (box(page, '.o_field_widget[name=bag_ids] th[data-name=actual_kg]'), 'Actual KG')])

    # 15. Cutting session
    go(page, f'/odoo/action-dotbd_garment_planning.action_garment_cutting_session/{SESSION}')
    page.locator('.o_field_widget[name=line_ids]').first.evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(600)
    shot(page, '19_Cutting_session.png', '15. Cutting session: Required, Cut Today, Total Cut, Still to Cut = Required - Total Cut', [
        (box(page, '.o_field_widget[name=line_ids] th[data-name=required_qty]'), 'Required'),
        (box(page, '.o_field_widget[name=line_ids] th[data-name=actual_cut_qty]'), 'Cut Today'),
        (box(page, '.o_field_widget[name=line_ids] th[data-name=total_cut_qty]'), 'Total Cut'),
        (box(page, '.o_field_widget[name=line_ids] th[data-name=balance_qty]'), 'Still to Cut')])

    # 16. Rejected goods report
    go(page, '/odoo/action-dotbd_garment_planning.action_garment_rejection', wait='.o_list_view')
    page.locator('.o_searchview_facet .o_facet_remove').first.click() if page.locator('.o_searchview_facet .o_facet_remove').count() else None
    page.wait_for_timeout(1200)
    shot(page, '20_Rejected_goods_report.png', '16. Rejected Goods: PDF Report and Excel Report (all, or the ticked ones)', [
        (union(box(page, 'button[name=action_print_report_pdf]'), box(page, 'button[name=action_export_report_excel]')), 'PDF / Excel')])
    with page.expect_download() as dl:
        page.locator('button[name=action_export_report_excel]').first.click()
    dl.value.save_as(os.path.join(OUT, 'Rejected Goods Report.xlsx'))
    resp = page.request.get(BASE + '/report/pdf/dotbd_garment_planning.report_gp_rejection/1,2')
    open(os.path.join(OUT, 'Rejected Goods Report.pdf'), 'wb').write(resp.body())
    browser.close()
    print('done', sorted(os.listdir(OUT)))
