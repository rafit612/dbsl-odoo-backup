(() => {
  if (window.__dir) return;
  const st = document.createElement('style');
  st.textContent = `#__cur{position:fixed;z-index:2147483647;pointer-events:none;left:0;top:0;transition:left .8s cubic-bezier(.4,0,.2,1),top .8s cubic-bezier(.4,0,.2,1)}#__cur svg{filter:drop-shadow(1px 2px 2px rgba(0,0,0,.45))}.__ring{position:fixed;z-index:2147483646;border:3px solid #f43f5e;border-radius:50%;pointer-events:none;animation:__p .6s ease-out forwards}@keyframes __p{from{width:8px;height:8px;margin:-4px;opacity:1}to{width:48px;height:48px;margin:-24px;opacity:0}}.__box{position:fixed;z-index:2147483645;border:4px solid #e11d48;border-radius:8px;pointer-events:none;box-shadow:0 0 0 4000px rgba(0,0,0,.14)}.__note{position:fixed;z-index:2147483646;background:#e11d48;color:#fff;font:600 17px system-ui;padding:5px 11px;border-radius:6px;pointer-events:none;white-space:nowrap}#__sub{position:fixed;z-index:2147483647;left:50%;bottom:24px;transform:translateX(-50%);max-width:80%;background:rgba(10,12,16,.88);color:#fff;font:500 23px/1.38 system-ui;padding:12px 24px;border-radius:10px;text-align:center;pointer-events:none;display:none}`;
  document.documentElement.appendChild(st);
  const cur = document.createElement('div'); cur.id = '__cur';
  cur.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24"><path d="M3 2l7 19 2.6-7.4L20 11z" fill="#fff" stroke="#111" stroke-width="1.6"/></svg>';
  const sub = document.createElement('div'); sub.id = '__sub'; document.documentElement.append(cur, sub);
  const p0 = JSON.parse(sessionStorage.__curpos || '[900,450]'); cur.style.left = p0[0] + 'px'; cur.style.top = p0[1] + 'px';
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const blurIn = root => { const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) if (/@(gmail|outlook|yahoo)\./i.test(n.nodeValue) && n.parentElement) n.parentElement.style.filter = 'blur(6px)'; };
  const blur = () => { blurIn(document.body); document.querySelectorAll('*').forEach(e => e.shadowRoot && blurIn(e.shadowRoot)); };
  blur(); setInterval(blur, 700);
  const deep = (x, y) => { let e = document.elementFromPoint(x, y); while (e && e.shadowRoot) { const i = e.shadowRoot.elementFromPoint(x, y); if (!i || i === e) break; e = i; } return e; };
  window.__dir = {
    k: 1, log: [],
    pt(x, y) { return [x * this.k, y * this.k]; },
    async move(x, y) { [x, y] = this.pt(x, y); cur.style.left = x + 'px'; cur.style.top = y + 'px'; sessionStorage.__curpos = JSON.stringify([x, y]); await sleep(850); },
    ring() { const d = document.createElement('div'); d.className = '__ring'; d.style.left = cur.style.left; d.style.top = cur.style.top; document.documentElement.appendChild(d); setTimeout(() => d.remove(), 700); },
    async click(x, y) { await this.move(x, y); this.ring(); await sleep(220); const [cx, cy] = this.pt(x, y); const e = deep(cx, cy);
      if (e) { const a = e.closest ? e.closest('a') : null; (a || e).click(); } await sleep(400); },
    async type(text) { for (const ch of text) { document.execCommand('insertText', false, ch); await sleep(45); } },
    box(x, y, w, h, note) { [x, y] = this.pt(x, y); w *= this.k; h *= this.k; const b = document.createElement('div'); b.className = '__box';
      Object.assign(b.style, {left: x + 'px', top: y + 'px', width: w + 'px', height: h + 'px'}); document.documentElement.appendChild(b);
      if (note) { const n = document.createElement('div'); n.className = '__note'; n.textContent = note; n.style.left = Math.max(8, x) + 'px'; n.style.top = Math.max(8, y - 38) + 'px'; document.documentElement.appendChild(n); } },
    clear() { document.querySelectorAll('.__box,.__note').forEach(n => n.remove()); },
    say(t) { sub.textContent = t; sub.style.display = t ? 'block' : 'none'; },
    async scene(text, secs, fn) { const t0 = Date.now(); this.say(text); if (fn) await fn(this);
      const left = secs * 1000 + 500 - (Date.now() - t0); if (left > 0) await sleep(left);
      this.clear(); this.say(''); this.log.push({t0, t1: Date.now(), text}); return this.log; },
    sleep,
  };
})();
