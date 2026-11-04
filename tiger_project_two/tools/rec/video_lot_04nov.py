"""Bangla walkthrough for Tiger (2026-11-04): why validating a delivery asks for the lot, and the two ways out."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REC = '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec'
sys.path.insert(0, HERE)
sys.path.insert(0, REC)
os.environ.setdefault('GP_BASE', 'http://127.0.0.1:8187')
from rec import *  # noqa: F401,F403
import narrate_bn  # noqa: F401  (voice)
import narrate

RAW = os.path.join(HERE, 'raw_04nov')
OUT = os.path.expanduser('~/Downloads/Tiger_Delivery_Lot_Fix_Bangla.mp4')
shutil.rmtree(RAW, ignore_errors=True)


def open_delivery(page, name):
    page.goto(BASE + '/odoo/action-stock.action_picking_tree_all')
    page.wait_for_selector('.o_data_row', timeout=60000)
    page.wait_for_timeout(800)
    return page.locator('.o_data_row').filter(has_text=name).first


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    ctx = browser.new_context(viewport=SIZE, timezone_id='Asia/Dhaka')
    page = ctx.new_page()
    page.goto(BASE + '/web/login')
    page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    state = ctx.storage_state()
    ctx.close()

    ctx = browser.new_context(viewport=SIZE, storage_state=state, record_video_dir=RAW, record_video_size=SIZE,
                              timezone_id='Asia/Dhaka')
    ctx.add_init_script(CURSOR_JS)
    page = ctx.new_page()
    h = Human(page, voice=True)
    row = open_delivery(page, 'Store/OUT/00001')
    h.sub('আসসালামু আলাইকুম। ডেলিভারি Validate করার সময় যে মেসেজটা আসছে, সেটা কেন আসে আর কীভাবে ঠিক করবেন, দেখাচ্ছি।')
    h.to(row)
    h.finish_voice()
    h.click(row, after=1500)
    wait_form(page)
    h.sub('এটা Store/OUT/00001 ডেলিভারি। Both Mirror, দুইশো ত্রিশ কেজি, পঁচিশ পিস।')
    h.to(page.locator('.o_field_widget[name=move_ids]').first)
    h.finish_voice()
    h.sub('Validate চাপলে এই উইন্ডোটা আসে: কোন lot বা LC থেকে মালটা যাবে।')
    h.click(page.locator('button[name=button_validate]').first, after=1800)
    page.wait_for_selector('.modal .o_data_row', timeout=30000)
    page.wait_for_timeout(600)
    h.finish_voice()
    h.box('.modal td[name=no_lot_qty]', 'lot ছাড়া স্টক', 'below')
    h.sub('লাল ঘরের সংখ্যাটা খেয়াল করুন। এই মালের কোনো lot নেই। ডেলিভারিটা আগে তৈরি হয়েছিল, তখন স্টকে lot ছিল না।')
    h.to(page.locator('.modal td[name=no_lot_qty]').first)
    h.finish_voice()
    h.sub('পরে Lot Generator বাকি স্টকে lot দিয়েছে, কিন্তু এই ডেলিভারির জন্য রাখা মালটা বাদ পড়েছে।')
    h.finish_voice()
    h.clear()
    h.sub('দুটো ঘর খালি রেখে Use these lots চাপলেই এই মেসেজটা আসে।')
    h.click(page.locator('.modal footer button[name=action_apply]').first, after=1500)
    page.wait_for_selector('.o_error_dialog, .modal:has-text("tracked by lot")', timeout=30000)
    page.wait_for_timeout(500)
    h.finish_voice()
    h.box('.modal:has-text("Lots there now") .modal-body', 'কোন lot আছে, মেসেজেই লেখা', 'above', last=True)
    h.sub('এখন মেসেজেই লেখা থাকে, Store এ কোন lot আছে আর কতটা ফ্রি।')
    h.to(page.locator('.modal:has-text("Lots there now") .modal-body').last)
    h.finish_voice()
    h.clear()
    h.click(page.locator('.modal:has-text("Lots there now") .modal-footer button').last, after=1000)
    h.sub('আগের ভার্সনে lot বেছে নিলেও এই মেসেজটা আবার আসত, সেটা একটা ভুল ছিল। আজকের আপডেটে ঠিক করা হয়েছে।')
    h.finish_voice()
    h.sub('ঠিক করার দুটো উপায়। প্রথমটা: Lots / Coils ঘরে ক্লিক করে স্টকের lot টা বেছে নিন।')
    h.click(page.locator('.modal td[name=lot_ids]').first, after=800)
    h.type('LOT')
    page.wait_for_timeout(900)
    h.click(page.locator('.o-autocomplete--dropdown-item').filter(has_text='LOT-BM').first, after=800)
    h.finish_voice()
    h.sub('তারপর Use these lots।')
    h.click(page.locator('.modal footer button[name=action_apply]').first, after=2500)
    page.wait_for_selector('.o_form_view .o_statusbar_status button.o_arrow_button_current:has-text("Done")', timeout=30000)
    h.finish_voice()
    h.box('.o_statusbar_status button.o_arrow_button_current', 'Done', 'below')
    h.sub('ডেলিভারি Done হয়ে গেছে, মাল ওই lot থেকে গেছে।')
    h.to(page.locator('.o_statusbar_status button.o_arrow_button_current').first)
    h.finish_voice()
    h.clear()

    row = open_delivery(page, 'Store/OUT/00002')
    h.sub('দ্বিতীয় উপায়, পরের ডেলিভারিতে দেখাচ্ছি।')
    h.click(row, after=1500)
    wait_form(page)
    h.click(page.locator('button[name=button_validate]').first, after=1800)
    page.wait_for_selector('.modal .o_data_row', timeout=30000)
    h.finish_voice()
    h.sub('এই মালের আসল LC নম্বর জানলে, Or Type the Lot / LC Number ঘরে LC নম্বরটা লিখে দিন।')
    h.click(page.locator('.modal td[name=lot_name]').first, after=800)
    h.type('LC-0925-077')
    page.wait_for_timeout(500)
    h.finish_voice()
    h.sub('Use these lots চাপলে মালটা এই LC নম্বরের lot পায়, আর ডেলিভারি Done।')
    h.click(page.locator('.modal footer button[name=action_apply]').first, after=2500)
    page.wait_for_selector('.o_form_view .o_statusbar_status button.o_arrow_button_current:has-text("Done")', timeout=30000)
    h.box('.o_statusbar_status button.o_arrow_button_current', 'Done', 'below')
    h.finish_voice()
    h.clear()
    h.sub('Lots ঘরে LC নম্বর লিখেও খোঁজা যায়, যদি lot টা কোনো LC এর অধীনে আসে।')
    h.finish_voice()
    h.sub('সামনে থেকে আমদানির মাল LC দিয়ে Receive করলে lot নিজে থেকেই LC নম্বর পাবে, তখন এই প্রশ্ন আর আসবে না। ধন্যবাদ।')
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(400)
    events = list(h.events)
    ctx.close()
    browser.close()

# edit: keep the speech, shorten the quiet stretches (page loads)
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
    segments.append((cursor, min(total, cursor + 0.8), 1.0))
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
