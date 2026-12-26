"""Pure-Python geometry helpers for offline SVG charts (no external CDN dependencies)."""

from datetime import datetime, timedelta

STATUS_COLORS = {
    "occupied": "#ef4444",
    "available": "#10b981",
    "cleaning": "#f59e0b",
    "reserved": "#6366f1",
    "maintenance": "#64748b",
}


def build_donut_segments(counts, radius=62):
    """Return list of SVG circle segment dicts for stroke-dasharray donut rendering."""
    circumference = 2 * 3.141592653589793 * radius
    total = sum((counts.get(k) or 0) for k in STATUS_COLORS) or 1
    segments = []
    offset = 0.0
    for key in ("occupied", "available", "cleaning", "reserved", "maintenance"):
        value = counts.get(key) or 0
        if value <= 0:
            continue
        length = (value / total) * circumference
        pct = round((value / total) * 100, 1)
        segments.append(
            {
                "key": key,
                "label": key.title(),
                "value": value,
                "pct": pct,
                "color": STATUS_COLORS[key],
                "dasharray": f"{length:.2f} {circumference:.2f}",
                "dashoffset": f"{-offset:.2f}",
            }
        )
        offset += length
    return segments, round(circumference, 2)


def build_trend_chart(daily_rows, days=7, width=520, height=180, pad_x=36, pad_y=24):
    """Build 7-day SVG polyline, area path, and labeled points from DB admission counts."""
    days = max(1, int(days))
    counts_by_day = {r["day"]: r["count"] for r in daily_rows}
    today = datetime.now().date()
    series = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        ds = d.strftime("%Y-%m-%d")
        series.append({"day": ds, "label": d.strftime("%b %d"), "count": counts_by_day.get(ds, 0)})

    max_val = max((p["count"] for p in series), default=1)
    y_max = max(max_val, 4)
    inner_w = width - pad_x * 2
    inner_h = height - pad_y * 2
    step_x = inner_w / max(len(series) - 1, 1)

    points = []
    for idx, p in enumerate(series):
        x = round(pad_x + idx * step_x, 1)
        y = round(pad_y + inner_h - (p["count"] / y_max) * inner_h, 1)
        points.append({**p, "x": x, "y": y})

    line_pts = " ".join(f"{p['x']},{p['y']}" for p in points)
    base_y = pad_y + inner_h
    area_path = (
        f"M {points[0]['x']},{base_y} "
        + " ".join(f"L {p['x']},{p['y']}" for p in points)
        + f" L {points[-1]['x']},{base_y} Z"
    )
    grid_lines = []
    for step in range(0, 5):
        val = round(y_max * step / 4)
        gy = round(pad_y + inner_h - (val / y_max) * inner_h, 1)
        grid_lines.append({"y": gy, "label": val})

    return {
        "width": width,
        "height": height,
        "pad_x": pad_x,
        "base_y": base_y,
        "line_points": line_pts,
        "area_path": area_path,
        "points": points,
        "grid_lines": grid_lines,
        "total_week": sum(p["count"] for p in series),
    }
