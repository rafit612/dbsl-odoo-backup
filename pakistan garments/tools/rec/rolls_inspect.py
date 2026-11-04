"""Inspect many rolls in one go (client voice note, 27 October): screenshots and a short video."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rec import *  # noqa: F401,F403
from annotate import annotate

OUT = os.path.expanduser('~/Downloads/Roll_Inspection_In_One_Go')
os.makedirs(OUT, exist_ok=True)
RAW = os.path.join(HERE, 'raw_rolls')
shutil.rmtree(RAW, ignore_errors=True)
FABRIC = 4


def snap(page, name, title, marks):
    page.evaluate("rc.sub('')")
    path = os.path.join(OUT, name)
    page.screenshot(path=path)
    annotate(path, title, [(page.locator(s).first.bounding_box() if page.locator(s).count() else None, l)
                           for s, l in marks])
    print('saved', name)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    state = logged_in_state(browser, 'admin', 'admin')
    ctx = browser.new_context(viewport=SIZE, storage_state=state, record_video_dir=RAW, record_video_size=SIZE)
    ctx.add_init_script(CURSOR_JS)
    page = ctx.new_page()
    h = Human(page)
    page.goto(f'{BASE}/odoo/action-dotbd_garment_planning.action_garment_fabric_plan/{FABRIC}')
    wait_form(page)
    h.move(700, 400)
    h.sub("Grey fabric rolls: 24 rolls, all still To Inspect.")
    h.click(page.locator('.o_notebook a.nav-link:text-is("Grey Fabric Rolls")').first, after=900)
    page.locator('button[name=action_bulk_rolls]').first.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(600)
    h.clear()
    snap(page, '1_Rolls_to_inspect.png', 'Grey fabric rolls: all "To Inspect" - one button for all of them',
         [('button[name=action_bulk_rolls]', 'Set Values / Inspect Many Rolls')])
    h.box('button[name=action_bulk_rolls]', 'Set Values / Inspect Many Rolls', 'right')
    h.pause(3)
    h.clear()
    h.sub("Open Set Values / Inspect Many Rolls.")
    h.click(page.locator('button[name=action_bulk_rolls]').first, after=1500)
    page.wait_for_selector('.modal .o_field_widget[name=line_ids]')
    page.wait_for_timeout(800)
    h.sub("Every roll is ticked. Untick a roll that is not checked yet, or Select All.")
    h.click(page.locator('.modal .o_field_widget[name=line_ids] .o_data_row .o_field_boolean_toggle input').nth(3), after=600)
    h.clear()
    snap(page, '2_Approve_selected.png', 'Tick the rolls (Select All or some), then Approve Selected or Reject Selected',
         [('.modal button[name=action_select_all]', 'Select All / Clear'),
          ('.modal button[name=action_approve_selected]', 'Approve Selected'),
          ('.modal button[name=action_reject_selected]', 'Reject Selected')])
    h.box('.modal button[name=action_approve_selected]', 'Approve Selected', 'above')
    h.pause(2.5)
    h.clear()
    h.click(page.locator('.modal button[name=action_approve_selected]').first, after=2500)
    page.locator('.o_field_widget[name=roll_passed_kg]').first.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(800)
    snap(page, '3_Rolls_approved.png', '23 rolls approved in one go; the unticked roll stays "To Inspect"',
         [('.o_notification', ''), ('.o_field_widget[name=roll_passed_kg]', 'Rolls Approved (kg)')])
    h.sub("23 rolls approved in one click. Roll 004 was left out and is still To Inspect.")
    h.box('.o_field_widget[name=roll_passed_kg]', 'Rolls Approved', 'right')
    h.pause(4.5)
    h.clear()
    h.sub("Any roll can still be rejected or held on its own.")
    h.pause(3)
    h.sub('')
    ctx.close()
    browser.close()

raw = os.path.join(RAW, sorted(os.listdir(RAW))[0])
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-vf', 'trim=start=3.6,setpts=PTS-STARTPTS', '-c:v', 'libx264',
                '-pix_fmt', 'yuv420p', '-crf', '21', '-r', '30', '-movflags', '+faststart',
                os.path.join(OUT, 'Roll_Inspection_In_One_Go.mp4')], check=True)
print('saved video')
