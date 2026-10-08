(() => {
  const charts = [...document.querySelectorAll('.live-chart')];
  if (!charts.length) return;
  const selector = document.querySelector('.chart-tenant');
  const resize = (canvas) => {
    const box = canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.max(320, Math.round(box.width * ratio));
    canvas.height = Math.round(170 * ratio);
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    return {ctx, width: canvas.width / ratio, height: canvas.height / ratio};
  };
  const draw = (canvas, points, key) => {
    const {ctx, width, height} = resize(canvas);
    const pad = {left: 42, right: 12, top: 12, bottom: 24};
    const w = width - pad.left - pad.right, h = height - pad.top - pad.bottom;
    const networkRate = key === 'network_rx_rate' || key === 'network_tx_rate';
    const counter = key === 'network_rx_rate' ? 'network_rx_bytes' : 'network_tx_bytes';
    const values = networkRate ? points.map((point, index) => {
      if (!index) return 0;
      const seconds = (Date.parse(point.time) - Date.parse(points[index - 1].time)) / 1000;
      const delta = Number(point[counter] || 0) - Number(points[index - 1][counter] || 0);
      return seconds > 0 && delta >= 0 ? delta / seconds : 0;
    }) : points.map((p) => Number(p[key] || 0));
    const max = key.endsWith('_pct') ? 100 : Math.max(1, ...values) * 1.12;
    ctx.clearRect(0, 0, width, height);
    ctx.font = '11px system-ui'; ctx.fillStyle = '#718096'; ctx.strokeStyle = '#e5e9f0';
    for (let i = 0; i < 5; i++) {
      const y = pad.top + h * i / 4;
      ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(width - pad.right, y); ctx.stroke();
      const axisValue = key.endsWith('_pct') ? `${100 - i * 25}%` : key === 'tenant_bytes' ? `${(max * (4 - i) / 4 / 1048576).toFixed(1)} MB` : networkRate ? `${(max * (4 - i) / 4 / 1048576).toFixed(2)} MB/s` : `${Math.round(max * (4 - i) / 4)}`;
      ctx.fillText(axisValue, 3, y + 4);
    }
    if (!values.length) {ctx.fillText('Collecting first sample…', pad.left + 8, pad.top + h / 2); return;}
    ctx.beginPath(); ctx.strokeStyle = '#65558f'; ctx.lineWidth = 2;
    values.forEach((v, i) => {
      const x = pad.left + (values.length < 2 ? w : w * i / (values.length - 1));
      const y = pad.top + h - Math.min(v, max) / max * h;
      if (!i) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    const last = values.at(-1);
    const label = key === 'tenant_bytes' ? `${(last / 1048576).toFixed(2)} MB` : key === 'active_calls' ? `${Math.round(last)} active` : networkRate ? `${(last / 1048576).toFixed(3)} MB/s` : `${last.toFixed(1)}%`;
    ctx.fillStyle = '#33264e'; ctx.font = '600 12px system-ui'; ctx.fillText(label, pad.left, height - 4);
  };
  const refresh = async () => {
    const slug = selector?.value || charts.find((c) => c.dataset.slug)?.dataset.slug || '';
    try {
      const response = await fetch(`/api/metrics${slug ? `?tenant=${encodeURIComponent(slug)}` : ''}`, {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) return;
      const data = await response.json();
      for (const canvas of charts) {
        const metric = canvas.dataset.metric;
        const rows = metric === 'tenant_bytes' || metric === 'active_calls' ? data.tenant : data.host;
        draw(canvas, rows || [], metric);
      }
    } catch (_) { /* The chart retries on its next polling cycle. */ }
  };
  selector?.addEventListener('change', refresh);
  refresh(); window.setInterval(refresh, 10000);
  window.addEventListener('resize', refresh, {passive: true});
})();
