/* Pure inline SVG chart renderers (offline, zero external CDN dependencies) */
(function () {
  "use strict";

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderDonut(segments, occupancyPct, totalLabel) {
    const circles = (segments || [])
      .map(
        (seg) => `
      <circle cx="80" cy="80" r="62" fill="none"
        stroke="${esc(seg.color)}" stroke-width="18"
        stroke-dasharray="${esc(seg.dasharray)}"
        stroke-dashoffset="${esc(seg.dashoffset)}"
        transform="rotate(-90 80 80)">
        <title>${esc(seg.label)}: ${seg.value} (${seg.pct}%)</title>
      </circle>`
      )
      .join("");

    const legend =
      segments && segments.length
        ? segments
            .map(
              (seg) => `
        <div class="legend-row">
          <span class="legend-label"><span class="legend-dot" style="background:${esc(seg.color)};"></span>${esc(seg.label)}</span>
          <span><strong>${seg.value}</strong> <span class="card-sub">(${seg.pct}%)</span></span>
        </div>`
            )
            .join("")
        : `<div class="card-sub">No beds configured yet.</div>`;

    return `
      <div class="donut-wrap">
        <svg viewBox="0 0 160 160" class="donut-svg" role="img" aria-label="Bed status donut chart">
          <circle cx="80" cy="80" r="62" fill="none" stroke="#e2e8f0" stroke-width="18"></circle>
          ${circles}
          <text x="80" y="76" text-anchor="middle" font-size="24" font-weight="800" fill="#0f172a">${esc(occupancyPct)}%</text>
          <text x="80" y="95" text-anchor="middle" font-size="11" font-weight="600" fill="#64748b">OCCUPIED</text>
        </svg>
        <div class="donut-legend">${legend}</div>
      </div>`;
  }

  function renderTrend(chart) {
    if (!chart || !Array.isArray(chart.points) || !chart.points.length) {
      return `<div class="empty-state">No trend data available.</div>`;
    }
    const grid = (chart.grid_lines || [])
      .map(
        (g) => `
      <line x1="${chart.pad_x}" y1="${g.y}" x2="${chart.width - chart.pad_x}" y2="${g.y}" stroke="#e2e8f0" stroke-width="1"></line>
      <text x="${chart.pad_x - 8}" y="${g.y + 4}" text-anchor="end" font-size="10" fill="#64748b">${g.label}</text>`
      )
      .join("");
    const points = chart.points
      .map(
        (p) => `
      <circle cx="${p.x}" cy="${p.y}" r="4.5" fill="#0d9488" stroke="#fff" stroke-width="2">
        <title>${esc(p.label)}: ${p.count} admission(s)</title>
      </circle>
      <text x="${p.x}" y="${chart.base_y + 16}" text-anchor="middle" font-size="10" fill="#64748b">${esc(p.label)}</text>`
      )
      .join("");
    return `
      <svg viewBox="0 0 ${chart.width} ${chart.height}" class="trend-svg" role="img" aria-label="7-day admissions trend">
        <defs>
          <linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#0d9488" stop-opacity="0.28"></stop>
            <stop offset="100%" stop-color="#0d9488" stop-opacity="0.02"></stop>
          </linearGradient>
        </defs>
        ${grid}
        <path d="${esc(chart.area_path)}" fill="url(#trendGrad)"></path>
        <polyline points="${esc(chart.line_points)}" fill="none" stroke="#0d9488" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"></polyline>
        ${points}
      </svg>`;
  }

  window.Charts = { renderDonut, renderTrend, esc };
})();
