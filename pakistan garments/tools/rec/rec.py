"""Screen-recording helpers: a visible cursor with click ripples, subtitles and red boxes drawn in the page."""
import math, os, random, time
from playwright.sync_api import sync_playwright

BASE = os.environ.get('GP_BASE', 'http://localhost:8179')
SIZE = {'width': 1440, 'height': 900}
random.seed(11)

CURSOR_JS = r"""
(() => {
  const install = () => {
    if (document.getElementById('rc-cursor')) return;
    const c = document.createElement('div'); c.id = 'rc-cursor';
    c.innerHTML = '<svg width="26" height="34" viewBox="0 0 26 34"><path d="M2 2 L2 27 L8.5 20.5 L13 31 L17 29.3 L12.6 19 L21.5 19 Z" fill="#111" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>';
    c.style.cssText = 'position:fixed;left:-50px;top:-50px;z-index:2147483647;pointer-events:none;filter:drop-shadow(1px 2px 2px rgba(0,0,0,.35))';
    document.documentElement.appendChild(c);
    window.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    window.addEventListener('mousedown', e => {
      const r = document.createElement('div');
      r.style.cssText = `position:fixed;left:${e.clientX-18}px;top:${e.clientY-18}px;width:36px;height:36px;border-radius:50%;border:3px solid rgba(230,160,0,.9);background:rgba(255,200,0,.25);z-index:2147483646;pointer-events:none;transition:all .45s ease-out`;
      document.documentElement.appendChild(r);
      requestAnimationFrame(() => { r.style.transform = 'scale(1.8)'; r.style.opacity = '0'; });
      setTimeout(() => r.remove(), 500);
    }, true);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
  window.rc = {
    layer() { let l = document.getElementById('rc-layer');
      if (!l) { l = document.createElement('div'); l.id = 'rc-layer';
        l.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483640;font-family:Roboto,"Segoe UI",Arial,sans-serif';
        document.documentElement.appendChild(l); }
      return l; },
    clear() { const l = document.getElementById('rc-layer'); if (l) l.innerHTML = ''; },
    sub(text) {
      let s = document.getElementById('rc-sub');
      if (!s) { s = document.createElement('div'); s.id = 'rc-sub';
        s.style.cssText = 'position:fixed;left:50%;bottom:26px;transform:translateX(-50%);max-width:1100px;background:rgba(20,20,20,.78);color:#fff;font:500 23px Roboto,"Segoe UI",Arial,sans-serif;padding:10px 20px;border-radius:6px;z-index:2147483641;pointer-events:none;text-align:center';
        document.documentElement.appendChild(s); }
      s.style.display = text ? 'block' : 'none'; s.textContent = text || '';
    },
    box(selector, note, side) {
      const el = document.querySelector(selector); if (!el) return false;
      const r = el.getBoundingClientRect(), p = 5;
      const b = document.createElement('div');
      b.style.cssText = `position:fixed;left:${r.left-p}px;top:${r.top-p}px;width:${r.width+2*p}px;height:${r.height+2*p}px;border:3px solid #e53935;border-radius:5px`;
      this.layer().appendChild(b);
      if (note) {
        const n = document.createElement('div'); n.textContent = note;
        n.style.cssText = 'position:fixed;background:#fff;color:#c62828;border:2px solid #e53935;font:600 18px Roboto,"Segoe UI",Arial,sans-serif;padding:5px 10px;border-radius:5px;box-shadow:0 2px 6px rgba(0,0,0,.18);max-width:520px';
        this.layer().appendChild(n);
        const w = n.offsetWidth, h = n.offsetHeight;
        let x = r.left - p, y = r.bottom + p + 8;
        if (side === 'above') y = r.top - p - h - 8;
        if (side === 'right') { x = r.right + p + 12; y = r.top + r.height / 2 - h / 2; }
        if (side === 'left') { x = r.left - p - w - 12; y = r.top; }
        if (y + h > window.innerHeight - 90) y = r.top - p - h - 8;
        n.style.left = Math.max(8, Math.min(x, window.innerWidth - w - 8)) + 'px';
        n.style.top = Math.max(8, y) + 'px';
      }
      return true;
    },
  };
})();
"""


class Human:
    def __init__(self, page, voice=False):
        self.page, self.x, self.y, self.n = page, 720, 520, 0
        self.voice, self.t0, self.busy_until, self.events = voice, time.time(), 0.0, []

    def move(self, x, y, speed=1.0):
        dist = math.hypot(x - self.x, y - self.y)
        steps = max(12, int(dist / 22 / speed))
        cx = (self.x + x) / 2 + random.uniform(-0.15, 0.15) * dist
        cy = (self.y + y) / 2 + random.uniform(-0.15, 0.15) * dist
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3 - 2 * t)
            self.page.mouse.move((1 - t) ** 2 * self.x + 2 * (1 - t) * t * cx + t * t * x,
                                 (1 - t) ** 2 * self.y + 2 * (1 - t) * t * cy + t * t * y)
            self.page.wait_for_timeout(12)
        self.x, self.y = x, y

    def to(self, locator, dx=0.5, dy=0.5):
        b = locator.bounding_box()
        if not b or b['y'] < 230 or b['y'] + b['height'] > SIZE['height'] - 110:
            locator.evaluate("e => e.scrollIntoView({block: 'center'})")
            self.page.wait_for_timeout(400)
            b = locator.bounding_box()
        self.move(b['x'] + b['width'] * dx + random.uniform(-3, 3), b['y'] + b['height'] * dy + random.uniform(-2, 2))
        self.page.wait_for_timeout(random.randint(180, 320))

    def click(self, locator, after=900):
        self.to(locator)
        self.page.mouse.down(); self.page.wait_for_timeout(90); self.page.mouse.up()
        self.page.wait_for_timeout(after)

    def type(self, text):
        for ch in text:
            self.page.keyboard.type(ch)
            self.page.wait_for_timeout(random.randint(60, 140))

    def pause(self, s):
        self.page.wait_for_timeout(int(s * 1000))

    def sub(self, text):
        if self.voice and text:
            from narrate import clip  # noqa: PLC0415
            wait = self.busy_until - time.time()
            if wait > 0:                       # the previous sentence is still being said
                self.page.wait_for_timeout(int(wait * 1000))
            path, secs = clip(text)
            now = time.time()
            self.events.append((now - self.t0, path))
            self.busy_until = now + secs + 0.5
        self.page.evaluate("t => rc.sub(t)", text)

    def finish_voice(self):
        """Let the last sentence end before the recording stops."""
        wait = self.busy_until - time.time()
        if wait > 0:
            self.page.wait_for_timeout(int(wait * 1000))

    def box(self, selector, note='', side='below', last=False):
        """Playwright selectors (:has-text, nth) are tagged first, then boxed by the tag."""
        loc = self.page.locator(selector)
        loc = loc.last if last else loc.first
        if not loc.count():
            return
        self.n += 1
        loc.evaluate("(e, n) => e.setAttribute('data-rc-box', n)", str(self.n))
        self.page.evaluate("([s, n, d]) => rc.box(s, n, d)", ['[data-rc-box="%s"]' % self.n, note, side])

    def clear(self):
        self.page.evaluate("rc.clear()")


def logged_in_state(browser, user, pw):
    ctx = browser.new_context(viewport=SIZE)
    page = ctx.new_page()
    page.goto(BASE + '/web/login')
    page.fill('input[name=login]', user)
    page.fill('input[name=password]', pw)
    page.click('button[type=submit]')
    page.wait_for_url('**/odoo**', timeout=120000)
    state = ctx.storage_state()
    ctx.close()
    return state


def wait_form(page):
    page.wait_for_selector('.o_form_view', timeout=30000)
    page.wait_for_timeout(900)
