"""Bangla demo (Tiger, 2026-11-18): administrator corrections — discount and refund on a paid invoice on an earlier
day, Change Date of an order with its delivery and invoice, bills and vendor payments by LC and PO (19.0.1.49.0).
Demo DB tiger2_corr (snapshot tiger2_corr_snap)."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_corrections')
OUT = os.path.expanduser('~/Downloads/Tiger_Admin_Corrections_Bangla.mp4')


def fill(h, page, name, value, date=False):
    box = page.locator('.modal-content div[name=%s]' % name).first
    h.click(box, after=400)
    inp = page.locator('.modal-content div[name=%s] input' % name).first
    inp.press('Control+a')
    h.type(value)
    # leave the box by clicking the window's title: Tab would open the next date box's calendar
    page.locator('.modal-title').first.click()
    page.wait_for_timeout(900)


subprocess.run([os.path.join(HERE, 'restore.sh'), 'tiger2_corr'], check=True)
with sync_playwright() as p:
    browser, ctx, page = open_browser(p, RAW)
    h = Human(page, voice=True)

    # 1. discount on a paid invoice, on an earlier day
    invoice_list(page)
    h.sub('আসসালামু আলাইকুম। এই ভিডিওতে অ্যাডমিনের জন্য তিনটা নতুন সুবিধা দেখাব। এগুলো শুধু অ্যাডমিন দেখতে পান।')
    h.finish_voice()
    h.sub('প্রথমটা, পেমেন্ট হয়ে যাওয়া ইনভয়েসে পরে ডিসকাউন্ট। এই ইনভয়েসটা Paid।')
    open_row(h, page, 'INV/2026/00002')
    h.finish_voice()
    button = page.locator('.o_form_statusbar button[name=action_mt_adjust_invoice]').first
    h.box('.o_form_statusbar button[name=action_mt_adjust_invoice]', 'নতুন বাটন', 'below')
    h.sub('বস বললেন আরও দুই হাজার টাকা কম হবে। Discount / Refund বাটন চাপছি।')
    h.to(button)
    h.finish_voice()
    h.clear()
    h.click(button, after=1800)
    h.sub('দুই হাজার টাকা লিখলাম, তারিখ বারো তারিখ দিলাম, আগের তারিখও দেওয়া যায়। কারণটাও লিখে রাখছি।')
    fill(h, page, 'amount', '2000')
    fill(h, page, 'date', '11/12/2026')
    fill(h, page, 'reason', 'Boss approved 2,000 less')
    h.finish_voice()
    h.box('.modal-content div[name=preview]', 'কী পোস্ট হবে', 'above')
    h.sub('Confirm এর আগেই নিচে দেখাচ্ছে কোন অ্যাকাউন্টে কত ডেবিট ক্রেডিট হবে। ইনভয়েস পেইড ছিল, তাই দুই হাজার টাকা কাস্টমারের অ্যাডভান্স হিসেবে থাকবে।')
    h.to(page.locator('.modal-content div[name=preview]').first)
    h.finish_voice()
    h.clear()
    h.click(page.locator('.modal-footer button[name=action_confirm]').first, after=1500)
    page.wait_for_selector('.o_breadcrumb:has-text("RINV")', timeout=30000)  # the credit note opens
    wait_form(page)
    h.box('div[name=invoice_date]', '১২ তারিখ', 'below')
    # said while the credit note is on screen, so the edit does not speed it away
    h.sub('Confirm চাপলাম। বারো তারিখের ক্রেডিট নোট তৈরি হয়ে পোস্ট হয়ে গেল।')
    h.to(page.locator('div[name=invoice_date]').first)
    h.finish_voice()
    h.clear()

    # 2. refund
    invoice_list(page)
    h.sub('টাকা ফেরত দিতে হলে একই বাটন, শুধু Refund বেছে নিন।')
    open_row(h, page, 'INV/2026/00003')
    h.click(page.locator('.o_form_statusbar button[name=action_mt_adjust_invoice]').first, after=1800)
    h.click(page.locator('.modal-content label').filter(has_text='Refund').first, after=900)
    h.finish_voice()
    h.sub('পনেরোশো টাকা, কোন ব্যাংক বা ক্যাশ থেকে দেবেন সেটা Paid From এ বেছে নিচ্ছি।')
    fill(h, page, 'amount', '1500')
    journal = page.locator('.modal-content div[name=journal_id] input').first
    h.to(journal)
    journal.click()
    h.type('Bank')
    option = page.locator('.o-autocomplete--dropdown-menu').get_by_text('Bank', exact=True).first
    option.wait_for(timeout=15000)
    page.wait_for_timeout(400)
    h.click(option, after=1200)
    h.finish_voice()
    h.box('.modal-content div[name=preview]', 'ক্রেডিট নোট + পেমেন্ট', 'above')
    h.sub('এখন ক্রেডিট নোটের সাথে কাস্টমারকে টাকা ফেরতের পেমেন্টও দেখাচ্ছে। Confirm চাপলে দুটোই হয়ে যায়, হিসাব মিলে থাকে।')
    h.to(page.locator('.modal-content div[name=preview]').first)
    h.finish_voice()
    h.clear()
    h.click(page.locator('.modal-footer button[name=action_confirm]').first, after=3000)
    wait_form(page)

    # 3. change date
    page.goto(BASE + '/odoo/action-sale.action_orders')
    page.wait_for_selector('.o_data_row', timeout=60000)
    page.wait_for_timeout(1200)
    h.sub('দ্বিতীয়টা, তারিখ বদলানো। এই অর্ডারটা আসলে দশ তারিখের।')
    open_row(h, page, 'S00001')
    h.click(page.locator('.o_form_statusbar button[name=action_mt_change_date]').first, after=1800)
    fill(h, page, 'new_date', '11/10/2026')
    h.finish_voice()
    h.box('.modal-content div[name=preview]', 'যা যা বদলাবে', 'above')
    h.sub('Change Date চেপে দশ তারিখ দিলাম। নিচে দেখাচ্ছে অর্ডার, ডেলিভারি আর ইনভয়েস, তিনটারই তারিখ একসাথে বদলাবে। স্টক আর হিসাব মিলে থাকবে।')
    h.to(page.locator('.modal-content div[name=preview]').first)
    h.finish_voice()
    h.clear()
    h.sub('Confirm চাপলাম। পারচেজ অর্ডার, ট্রান্সফার, ইনভয়েস, বিল আর পেমেন্টেও এই বাটন আছে।')
    h.click(page.locator('.modal-footer button[name=action_confirm]').first, after=3000)
    h.finish_voice()

    # 4. bills and vendor payments by LC and PO
    page.goto(BASE + '/odoo/action-account.action_move_in_invoice_type')
    page.wait_for_selector('.o_data_row', timeout=60000)
    page.wait_for_timeout(1200)
    h.box('.o_list_table th[data-name=mt_track_lc_id]', 'LC', 'below')
    h.box('.o_list_table th[data-name=mt_track_po_id]', 'PO', 'below')
    h.sub('তৃতীয়টা, বিলে এখন LC আর PO নাম্বার দেখা যায়, এগুলো দিয়ে খোঁজা আর গ্রুপ করা যায়।')
    h.to(page.locator('.o_data_row').first)
    h.finish_voice()
    h.clear()
    page.goto(BASE + '/odoo/action-account.action_account_payments_payable')
    page.wait_for_selector('.o_data_row', timeout=60000)
    page.wait_for_timeout(1200)
    h.box('.o_list_table th[data-name=mt_track_lc_id]', 'LC', 'below')
    h.box('.o_list_table th[data-name=mt_purchase_id]', 'PO', 'below')
    h.sub('সাপ্লায়ারের পেমেন্টেও বিল থেকে LC আর PO নিজে থেকে বসে যায়। ধন্যবাদ।')
    h.to(page.locator('.o_data_row').first)
    h.finish_voice()
    h.clear()
    h.sub('')
    page.wait_for_timeout(400)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
