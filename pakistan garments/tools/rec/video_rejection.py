"""Final garment rejection, start to end (client question, 4 November): where and how it is registered.

Recorded like a person showing it on a call: the voice runs on, things happen while it talks, and
waits for loading are shortened afterwards."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec')
from rec import *  # noqa: F401,F403
import narrate_cs  # noqa: F401  (edge-tts voice, no key)
import narrate

RAW = os.path.join(HERE, 'raw_rejection')
OUT_DIR = os.path.expanduser('~/Downloads/Final_Garment_Rejection_Flow')
OUT = os.path.join(OUT_DIR, 'Final_Garment_Rejection_Flow.mp4')
SO, MO, CHECK, OUT_PICKING = 8, 72, 143, 67
shutil.rmtree(RAW, ignore_errors=True)
os.makedirs(OUT_DIR, exist_ok=True)
narrate.SPOKEN += [('WH/MO/00050', 'production order fifty'), ('S00008', 'S eight')]


def open_record(page, path):
    page.goto(BASE + path)
    wait_form(page)


def pick(page, h, field, text, choice=None):
    inp = page.locator(f'.o_form_view div[name={field}] input').first
    h.click(inp, after=250)
    h.type(text)
    page.wait_for_timeout(900)
    h.click(page.locator('.o-autocomplete--dropdown-item').filter(has_text=choice or text).first, after=600)


def shot(page, name):
    page.evaluate("rc.sub('')")
    page.screenshot(path=os.path.join(OUT_DIR, name))
    page.evaluate("rc.clear()")


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    state = logged_in_state(browser, 'admin', 'admin')
    ctx = browser.new_context(viewport=SIZE, storage_state=state, record_video_dir=RAW, record_video_size=SIZE)
    ctx.add_init_script(CURSOR_JS)
    page = ctx.new_page()
    h = Human(page, voice=True)

    # 0. the order
    open_record(page, f'/odoo/action-sale.action_orders/{SO}')
    h.move(640, 420)
    h.sub("Let me show you the whole flow for garments rejected at the final inspection, from start to end.")
    row = '.o_field_widget[name=order_line] .o_data_row:has-text("(Red, L)")'
    h.box(row, 'Red L: 200 pieces ordered', 'below')
    h.to(page.locator(row).first, dx=0.3)
    h.finish_voice()
    h.sub("I'll use this order. The Red, size large line has two hundred pieces, all produced and waiting for delivery.")
    h.finish_voice()
    h.clear()

    # 1. the final inspection fails, with remarks
    h.sub("Step one is the final inspection. I open the production order of Red large, and its quality checks.")
    open_record(page, f'/odoo/action-mrp.mrp_production_action/{MO}')
    h.box('button[name=action_garment_quality_checks]', 'Quality Checks', 'below')
    h.click(page.locator('button[name=action_garment_quality_checks]').first, after=1800)
    page.wait_for_selector('.o_list_view')
    h.clear()
    h.finish_voice()
    h.sub("I open the final garment inspection.")
    h.click(page.locator('.o_data_row:has-text("Final garment inspection") td[name=title]').first, after=1800)
    wait_form(page)
    h.finish_voice()
    h.sub("Twenty pieces failed, so I press Fail, and write what we found in Remarks.")
    h.box('.o_form_statusbar button:has-text("Fail")', 'Fail', 'below')
    h.click(page.locator('.o_form_statusbar button:has-text("Fail")').first, after=1500)
    h.clear()
    note = page.locator('.o_field_widget[name=additional_note] textarea').first
    note.evaluate("e => e.scrollIntoView({block: 'center'})")
    h.click(note, after=300)
    h.type('20 pcs rejected: oil stains and miss stitches')
    h.click(page.locator('.o_form_button_save').first, after=1200)
    h.box('.o_field_widget[name=additional_note]', 'Remarks', 'above')
    h.finish_voice()
    shot(page, '1_Final_inspection_failed.png')
    h.clear()

    # 2. register the rejected garments
    h.sub("Step two: I register the rejected garments. Garments, Quality, Rejected Goods.")
    page.goto(BASE + '/odoo/action-dotbd_garment_planning.action_garment_plan')
    page.wait_for_selector('.o_kanban_view, .o_list_view')
    page.wait_for_timeout(800)
    h.click(page.locator('.o_menu_sections button:has-text("Quality"), .o_menu_sections a:has-text("Quality")').first, after=700)
    h.click(page.locator('.dropdown-item:has-text("Rejected Goods"), .o-dropdown-item:has-text("Rejected Goods")').first, after=1800)
    page.wait_for_selector('.o_list_view')
    h.finish_voice()
    h.sub("I press New.")
    h.click(page.locator('.o_list_button_add, button.o-kanban-button-new').first, after=1500)
    wait_form(page)
    h.finish_voice()
    h.sub("I choose the garment plan of the order, and the stage: Finishing, which is the final inspection.")
    pick(page, h, 'plan_id', 'GP/2026/0009')
    h.click(page.locator('.o_form_view div[name=stage] .o_select_menu').first, after=600)
    h.click(page.locator('.o_select_menu_item').filter(has_text='Finishing').first, after=600)
    h.finish_voice()
    h.sub("Then the garment, Red large, and the quantity: twenty pieces.")
    pick(page, h, 'product_id', 'TS-202', '(Red, L)')
    qty = page.locator('.o_form_view div[name=qty] input').first
    h.click(qty, after=200)
    page.keyboard.press('Control+a')
    h.type('20')
    h.finish_voice()
    h.sub("Where the pieces are, the defects, and the reason.")
    pick(page, h, 'location_id', 'WH/Stock')
    pick(page, h, 'defect_ids', 'Oil stain')
    pick(page, h, 'defect_ids', 'Miss stitch')
    reason = page.locator('.o_form_view div[name=reason] input').first
    h.click(reason, after=200)
    h.type('Final inspection')
    h.click(page.locator('.o_form_button_save').first, after=1500)
    h.finish_voice()
    shot(page, '2_Rejected_goods_registered.png')

    # 3. the decision
    h.sub("Step three is the decision. Rework sends them back to be repaired, Downgrade keeps them as second quality, and Scrap takes them out of stock.")
    for name in ('action_rework', 'action_downgrade', 'action_scrap'):
        h.box(f'button[name={name}]', '', 'below')
    h.to(page.locator('button[name=action_downgrade]').first)
    h.finish_voice()
    h.clear()
    h.sub("These twenty cannot be repaired, so I scrap them.")
    h.click(page.locator('button[name=action_scrap]').first, after=2200)
    h.box('.o_form_statusbar .o_arrow_button_current, .o_statusbar_status .o_arrow_button_current', 'Decision Taken', 'below')
    h.finish_voice()
    shot(page, '3_Decision_scrap.png')
    h.clear()

    # 4. the sales order and the delivery
    h.sub("Step four. Back on the sales order, the line still shows two hundred ordered, and twenty rejected.")
    open_record(page, f'/odoo/action-sale.action_orders/{SO}')
    cell = row + ' td[name=garment_rejected_qty]'
    h.box(row, '', 'below')
    h.box(cell, 'Rejected: 20', 'below')
    h.to(page.locator(cell).first)
    h.finish_voice()
    shot(page, '4_Sales_order_rejected.png')
    h.clear()
    h.sub("And the delivery now waits for one hundred eighty pieces of Red large, not two hundred. The chatter says why.")
    open_record(page, f'/odoo/action-stock.action_picking_tree_all/{OUT_PICKING}')
    line = '.o_notebook .o_data_row:has-text("(Red, L)")'
    h.box(line, '180 to deliver', 'below')
    h.box('.o-mail-Message:has-text("(Red, L) rejected")', 'Why', 'below')
    h.to(page.locator(line).first, dx=0.6)
    h.finish_voice()
    shot(page, '5_Delivery_180.png')
    h.clear()

    # 5. deliver
    h.sub("Step five. I validate the delivery. No backorder is made for the rejected pieces.")
    h.click(page.locator('button[name=button_validate]').first, after=3000)
    if page.locator('.modal button:has-text("No Backorder")').count():
        h.click(page.locator('.modal button:has-text("No Backorder")').first, after=2500)
    h.box('.o_statusbar_status .o_arrow_button_current', 'Done', 'below')
    h.finish_voice()
    h.clear()
    h.sub("On the order: two hundred ordered, one hundred eighty delivered, twenty rejected. The order keeps what the buyer ordered.")
    open_record(page, f'/odoo/action-sale.action_orders/{SO}')
    h.box(row + ' td[name=product_uom_qty]', 'Ordered 200', 'above')
    h.box(row + ' td[name=garment_rejected_qty]', 'Rejected 20', 'below')
    h.box(row + ' td[name=qty_delivered]', 'Delivered 180', 'below')
    h.to(page.locator(row + ' td[name=qty_delivered]').first)
    h.finish_voice()
    shot(page, '6_Order_delivered_180.png')
    h.clear()

    # 6. close and report
    h.sub("Last, the report. Rejected Goods has a PDF and an Excel report of everything rejected.")
    page.goto(BASE + '/odoo/action-dotbd_garment_planning.action_garment_rejection')
    page.wait_for_selector('.o_list_view')
    page.wait_for_timeout(1000)
    if page.locator('.o_searchview_facet .o_facet_remove').count():
        h.click(page.locator('.o_searchview_facet .o_facet_remove').first, after=1200)
    h.box('button[name=action_print_report_pdf]', '', 'below')
    h.box('button[name=action_export_report_excel]', 'PDF / Excel', 'below')
    h.box('.o_data_row:has-text("(Red, L)")', '', 'below')
    h.to(page.locator('button[name=action_export_report_excel]').first)
    h.finish_voice()
    shot(page, '7_Rejected_goods_report.png')
    h.clear()
    h.sub("So: fail the final inspection, register the rejected goods, take the decision, and the order and the delivery follow by themselves.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(400)
    events = list(h.events)
    ctx.close()
    browser.close()

# ── Edit: keep the speech, shorten the quiet stretches (page loads) ────
TRIM, KEEP_GAP = 2.0, 0.45
raw = os.path.join(RAW, sorted(f for f in os.listdir(RAW) if f.endswith('.webm'))[0])
speech = sorted((at - TRIM, at - TRIM + narrate.duration(path), path) for at, path in events)
total = narrate.duration(raw) - TRIM
segments, cursor, mapped, out_t = [], 0.0, [], 0.0
for start, end, path in speech:
    if start > cursor:
        gap = start - cursor
        speed = max(gap / KEEP_GAP, 1.0) if cursor else max(gap / 0.3, 1.0)
        segments.append((cursor, start, speed))
        out_t += gap / speed
    mapped.append((out_t, path))
    segments.append((start, end, 1.0))
    out_t += end - start
    cursor = end
if total > cursor:
    segments.append((cursor, min(total, cursor + 0.6), 1.0))
parts, labels = [], ''
for i, (a, b, speed) in enumerate(segments):
    parts.append(f'[0:v]trim=start={a + TRIM:.3f}:end={b + TRIM:.3f},setpts=(PTS-STARTPTS)/{speed:.4f}[v{i}]')
    labels += f'[v{i}]'
parts.append(f'{labels}concat=n={len(segments)}:v=1:a=0,fps=30[out]')
silent = os.path.join(RAW, 'silent.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-filter_complex', ';'.join(parts), '-map', '[out]',
                '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '21', '-movflags', '+faststart', silent], check=True)
narrate.mix(silent, mapped, OUT, trim=0)
print('saved', OUT, 'speech %.0fs of %.0fs' % (sum(e - s for s, e, _ in speech), narrate.duration(OUT)))
