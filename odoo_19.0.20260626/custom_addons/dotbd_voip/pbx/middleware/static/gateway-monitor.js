(() => {
  const charts = [...document.querySelectorAll('.gateway-chart')];
  if (!charts.length || !window.gatewaySlug) return;
  const colors = {requests: '#65558f', suspicious: '#b4434b', bytes_in: '#297b9b', bytes_out: '#d08b27'};
  const draw = (canvas, rows) => {
    const box = canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    const width = Math.max(320, Math.round(box.width * ratio));
    const height = Math.round(190 * ratio);
    canvas.width = width; canvas.height = height;
    const ctx = canvas.getContext('2d'); ctx.scale(ratio, ratio);
    const w = width / ratio, h = height / ratio;
    const pad = {left: 45, right: 12, top: 12, bottom: 27};
    const pw = w - pad.left - pad.right, ph = h - pad.top - pad.bottom;
    const kind = canvas.dataset.kind;
    const keys = kind === 'usage' ? ['requests'] : kind === 'bandwidth' ? ['bytes_in', 'bytes_out'] : ['suspicious'];
    const scale = kind === 'bandwidth' ? 1048576 : 1;
    const values = rows.flatMap((row) => keys.map((key) => Number(row[key] || 0) / scale));
    const max = Math.max(1, ...values) * 1.15;
    ctx.clearRect(0, 0, w, h); ctx.font = '11px system-ui'; ctx.fillStyle = '#718096'; ctx.strokeStyle = '#e5e9f0';
    for (let i = 0; i < 5; i++) {
      const y = pad.top + ph * i / 4;
      ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
      ctx.fillText((max * (4 - i) / 4).toFixed(kind === 'bandwidth' ? 1 : 0), 4, y + 4);
    }
    if (!rows.length) {ctx.fillText('No gateway events yet', pad.left + 8, pad.top + ph / 2); return;}
    keys.forEach((key, series) => {
      ctx.beginPath(); ctx.strokeStyle = colors[key]; ctx.lineWidth = 2;
      rows.forEach((row, index) => {
        const x = pad.left + (rows.length < 2 ? pw : pw * index / (rows.length - 1));
        const y = pad.top + ph - Math.min(Number(row[key] || 0) / scale, max) / max * ph;
        if (!index) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke(); ctx.fillStyle = colors[key]; ctx.fillRect(pad.left + series * 120, h - 15, 9, 9);
      ctx.fillStyle = '#46536a'; ctx.fillText(kind === 'bandwidth' ? `${key.replace('bytes_', '')} MB` : key, pad.left + 14 + series * 120, h - 7);
    });
  };
  const refresh = async () => {
    try {
      const response = await fetch(`/api/gateway/${encodeURIComponent(window.gatewaySlug)}/metrics`, {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) return;
      const rows = await response.json(); charts.forEach((chart) => draw(chart, rows));
    } catch (_) { /* Retry on the next refresh. */ }
  };
  refresh(); window.setInterval(refresh, 60000);
  window.addEventListener('resize', refresh, {passive: true});
})();
