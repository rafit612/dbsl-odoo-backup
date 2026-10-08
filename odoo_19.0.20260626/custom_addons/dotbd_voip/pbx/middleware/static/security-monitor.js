(() => {
  const countryNames = (() => {
    try { return new Intl.DisplayNames(['en'], {type: 'region'}); }
    catch (_) { return null; }
  })();
  document.querySelectorAll('[data-country-code]').forEach((node) => {
    const code = node.dataset.countryCode || '';
    if (code && countryNames) {
      try { node.textContent = `${countryNames.of(code)} (${code})`; }
      catch (_) { node.textContent = code; }
    } else if (!code) {
      node.textContent = 'Unknown';
    }
  });
  const charts = [...document.querySelectorAll('.security-chart')];
  if (!charts.length) return;

  const colors = {requests: '#65558f', crawlers: '#d39d24', auth_failures: '#c24c55', probes: '#8d2632', blocked: '#287a5a'};
  const resize = (canvas) => {
    const box = canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.max(320, Math.round(box.width * ratio));
    canvas.height = Math.round(190 * ratio);
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    return {ctx, width: canvas.width / ratio, height: canvas.height / ratio};
  };
  const draw = (canvas, rows) => {
    const {ctx, width, height} = resize(canvas);
    const pad = {left: 38, right: 12, top: 12, bottom: 25};
    const plotWidth = width - pad.left - pad.right;
    const plotHeight = height - pad.top - pad.bottom;
    const kind = canvas.dataset.chart;
    const keys = kind === 'traffic' ? ['requests', 'crawlers'] : ['auth_failures', 'probes', 'blocked'];
    const max = Math.max(1, ...rows.flatMap((row) => keys.map((key) => Number(row[key] || 0)))) * 1.15;
    ctx.clearRect(0, 0, width, height);
    ctx.font = '11px system-ui'; ctx.fillStyle = '#718096'; ctx.strokeStyle = '#e5e9f0';
    for (let i = 0; i < 5; i++) {
      const y = pad.top + plotHeight * i / 4;
      ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(width - pad.right, y); ctx.stroke();
      ctx.fillText(String(Math.round(max * (4 - i) / 4)), 4, y + 4);
    }
    if (!rows.length) {ctx.fillText('Collecting first sample…', pad.left + 8, pad.top + plotHeight / 2); return;}
    keys.forEach((key) => {
      ctx.beginPath(); ctx.strokeStyle = colors[key]; ctx.lineWidth = 2;
      rows.forEach((row, index) => {
        const x = pad.left + (rows.length < 2 ? plotWidth : plotWidth * index / (rows.length - 1));
        const y = pad.top + plotHeight - Number(row[key] || 0) / max * plotHeight;
        if (!index) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
    const legend = keys.map((key, i) => {
      ctx.fillStyle = colors[key]; ctx.fillRect(pad.left + i * 118, height - 13, 9, 9);
      ctx.fillStyle = '#46536a'; ctx.fillText(key.replace('_', ' '), pad.left + 14 + i * 118, height - 5);
    });
  };
  const refresh = async () => {
    try {
      const response = await fetch('/api/security/metrics', {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) return;
      const rows = await response.json();
      charts.forEach((chart) => draw(chart, rows));
    } catch (_) { /* Retry on the next refresh cycle. */ }
  };
  refresh(); window.setInterval(refresh, 60000);
  window.addEventListener('resize', refresh, {passive: true});
})();
