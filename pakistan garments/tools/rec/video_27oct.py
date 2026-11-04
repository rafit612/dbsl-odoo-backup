"""Walkthrough of the 27 October requirements, recorded like a person using Odoo."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rec import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_27oct')
OUT = os.path.expanduser('~/Downloads/Garment_Enhancements_27_October/Garment_Enhancements_27_October.mp4')
shutil.rmtree(RAW, ignore_errors=True)
SO, PLAN, FB, PACK, FABRIC_BAGS, SESSION = 8, 9, 7, 3, 2, 8


def tab(page, h, name):
    h.click(page.locator(f'.o_notebook a.nav-link:text-is("{name}")').first, after=900)


def open_record(page, path):
    page.goto(BASE + path)
    wait_form(page)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    state = logged_in_state(browser, 'admin', 'admin')
    ctx = browser.new_context(viewport=SIZE, storage_state=state, record_video_dir=RAW, record_video_size=SIZE,
                              accept_downloads=True)
    ctx.add_init_script(CURSOR_JS)
    page = ctx.new_page()
    h = Human(page, voice=True)

    # the order
    open_record(page, f'/odoo/action-sale.action_orders/{SO}')
    h.move(650, 420)
    h.sub("A garment order. Under the lines, the total garment quantity: pieces and dozens.")
    page.locator('div[name=garment_total_qty]').evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(500)
    h.box('div[name=garment_total_qty]', 'Total Garment Quantity', 'above')
    h.to(page.locator('div[name=garment_total_qty]'), dx=0.3)
    h.pause(4)
    h.clear()
    h.sub("100 pieces of Black L were rejected at final inspection. The line keeps 300 ordered and shows the 100 rejected.")
    row = '.o_field_widget[name=order_line] .o_data_row:has-text("(Black, L)")'
    h.box(row, '', 'below')
    h.box(row + ' td[name=garment_rejected_qty]', 'Rejected', 'below')
    h.to(page.locator(row + ' td[name=garment_rejected_qty]').first)
    h.pause(5)
    h.clear()
    h.sub("The buyer's number is now called PO #.")
    tab(page, h, 'Export')
    h.box('.o_field_widget[name=export_reference]', 'PO #', 'right')
    h.pause(3.5)
    h.clear()
    h.sub("And the delivery no longer waits for the rejected pieces.")
    h.click(page.locator('button[name=action_view_delivery]').first, after=2000)
    if page.locator('.o_list_view').count():
        h.click(page.locator('.o_data_row:has-text("Ready"), .o_data_row:has-text("Waiting")').first, after=1500)
    wait_form(page)
    line = '.o_notebook .o_data_row:has-text("(Black, L)")'
    h.box(line, '300 ordered: 200 left to deliver', 'below')
    h.box('.o-mail-Message:has-text("rejected at inspection")', 'Why', 'below')
    h.to(page.locator(line).first, dx=0.6)
    h.pause(5)
    h.clear()

    # the plan
    h.sub("On the garment plan, the stages are now in working order. Packing comes before Delivery.")
    open_record(page, f'/odoo/action-dotbd_garment_planning.action_garment_plan/{PLAN}')
    h.box('div[name=stage_strip]', '', 'below')
    h.to(page.locator('div[name=stage_strip] span:has-text("Packing")').first)
    h.pause(5)
    h.clear()

    # the final BOM
    h.sub("The final BOM is now per dozen: one garment and twelve garments, no more 100 pieces.")
    open_record(page, f'/odoo/action-dotbd_garment_planning.action_garment_final_bom/{FB}')
    tab(page, h, 'BOM Lines')
    page.locator('.o_field_widget[name=bom_line_ids] thead').evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(500)
    h.box('.o_field_widget[name=bom_line_ids] th[data-name=garment_qty_per_piece]', 'Per Piece', 'above')
    h.box('.o_field_widget[name=bom_line_ids] th[data-name=garment_qty_per_dozen]', 'Per Dozen', 'right')
    h.to(page.locator('.o_field_widget[name=bom_line_ids] .o_data_row').first, dx=0.55)
    h.pause(4.5)
    h.clear()
    page.evaluate("window.scrollTo(0, 0)")
    h.sub("And the BOM comes in Excel too.")
    h.box('button[name=action_export_excel]', 'Excel', 'below')
    h.pause(1.5)
    with page.expect_download():
        h.click(page.locator('button[name=action_export_excel]').first, after=1500)
    h.clear()

    # packing, one colour per carton
    h.sub("Packing: Ready to Pack shows the garments produced and in the store.")
    open_record(page, f'/odoo/action-dotbd_garment_planning.action_garment_packing_plan/{PACK}')
    h.box('.o_field_widget[name=qty_ready]', 'Ready to Pack', 'right')
    h.to(page.locator('.o_field_widget[name=qty_ready]').first)
    h.pause(4)
    h.clear()
    tab(page, h, 'Carton Ratio')
    page.locator('.o_field_widget[name=ratio_mix]').evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(500)
    h.sub("The carton holds 24. Black 4, 8, 8, 4 is one carton; Red 4, 8, 8, 4 is the next. One colour per carton.")
    h.box('.o_field_widget[name=ratio_mix]', 'One colour per carton', 'right')
    h.box('.o_field_widget[name=ratio_summary]', '', 'below')
    h.to(page.locator('.o_field_widget[name=ratio_mix] input').first)
    h.pause(5.5)
    h.clear()
    page.evaluate("window.scrollTo(0, 0)")
    h.sub("Number the Cartons.")
    h.click(page.locator('button[name=action_generate_cartons]').first, after=2500)
    tab(page, h, 'Cartons')
    page.locator('.o_field_widget[name=carton_ids]').evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(600)
    h.sub("Every carton has 24 pieces, one colour each.")
    h.box('.o_field_widget[name=carton_ids] th[data-name=qty_pieces]', '24 pieces', 'above')
    h.to(page.locator('.o_field_widget[name=carton_ids] .o_data_row').nth(2), dx=0.3)
    h.pause(3)
    h.clear()
    h.click(page.locator('.o_field_widget[name=carton_ids] .o_data_row').first.locator('button:has-text("Contents")'), after=1500)
    h.sub("Carton 0001: Black only, S 4, M 8, L 8, XL 4.")
    h.box('.modal .o_field_widget[name=line_ids]', '', 'below')
    h.pause(4)
    h.clear()
    page.keyboard.press('Escape')
    page.wait_for_timeout(800)

    # bags
    h.sub("Yarn bags: one weight for many bags at once.")
    open_record(page, f'/odoo/action-dotbd_garment_planning.action_garment_fabric_plan/{FABRIC_BAGS}')
    tab(page, h, 'Bag Register')
    page.locator('button[name=action_bulk_bags]').first.evaluate("e => e.scrollIntoView({block: 'center'})")
    h.click(page.locator('button[name=action_bulk_bags]').first, after=1500)
    page.wait_for_selector('.modal .o_field_widget[name=line_ids]')
    h.sub("All bags are ticked. Clear, then tick only the ones to set - or Select All.")
    h.click(page.locator('.modal button[name=action_clear]').first, after=1200)
    toggles = page.locator('.modal .o_field_widget[name=line_ids] .o_data_row .o_field_boolean_toggle input')
    for i in range(10, 16):
        h.click(toggles.nth(i), after=350)
    h.click(page.locator('.modal .o_field_widget[name=value] input').first, after=300)
    h.type('24.85')
    h.sub("Type the weight once, and Apply to Selected.")
    h.box('.modal button[name=action_apply]', 'Apply to Selected', 'above')
    h.pause(1.5)
    h.clear()
    h.click(page.locator('.modal button[name=action_apply]').first, after=2500)
    page.locator('.o_field_widget[name=bag_ids] .o_data_row').nth(10).evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(600)
    h.sub("Bags 011 to 016 now weigh 24.85. Any bag can still be changed on its own.")
    h.box('.o_field_widget[name=bag_ids] .o_data_row:nth-child(11)', '', 'below')
    h.box('.o_field_widget[name=bag_ids] .o_data_row:nth-child(16)', '', 'below')
    h.pause(4.5)
    h.clear()

    # cutting
    h.sub("Cutting session: Required, Cut Today, Total Cut of all sessions, and Still to Cut.")
    open_record(page, f'/odoo/action-dotbd_garment_planning.action_garment_cutting_session/{SESSION}')
    page.locator('.o_field_widget[name=line_ids] thead').evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(500)
    for col, note in (('required_qty', 'Required'), ('actual_cut_qty', 'Cut Today'),
                      ('total_cut_qty', 'Total Cut'), ('balance_qty', 'Still to Cut')):
        h.box(f'.o_field_widget[name=line_ids] th[data-name={col}]', note, 'above')
    h.to(page.locator('.o_field_widget[name=line_ids] .o_data_row td[name=balance_qty]').first)
    h.pause(5)
    h.clear()

    # rejected goods report
    h.sub("Rejected goods now have a report, in PDF and in Excel.")
    page.goto(BASE + '/odoo/action-dotbd_garment_planning.action_garment_rejection')
    page.wait_for_selector('.o_list_view')
    page.wait_for_timeout(1000)
    if page.locator('.o_searchview_facet .o_facet_remove').count():
        h.click(page.locator('.o_searchview_facet .o_facet_remove').first, after=1200)
    h.box('button[name=action_print_report_pdf]', '', 'below')
    h.box('button[name=action_export_report_excel]', 'PDF / Excel', 'below')
    h.pause(3)
    h.clear()
    with page.expect_download():
        h.click(page.locator('button[name=action_export_report_excel]').first, after=1500)
    h.sub("That is all for this round.")
    h.pause(1.0)
    h.finish_voice()
    h.sub('')
    h.pause(0.5)
    ctx.close()
    browser.close()

raw = os.path.join(RAW, sorted(os.listdir(RAW))[0])
silent = os.path.join(RAW, 'silent.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-vf', 'trim=start=3.6,setpts=PTS-STARTPTS',
                '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '21', '-r', '30', '-movflags', '+faststart', silent],
               check=True)
from narrate import mix  # noqa: E402
mix(silent, h.events, OUT, trim=3.6)
print('saved', OUT)
