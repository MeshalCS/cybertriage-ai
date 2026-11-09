"""Dependency-free SVG charts for experiment reports.

Design rules (from the dataviz method): one series in one validated hue (light #2a78d6 /
dark #3987e5, both pass the palette checks against their surfaces), y axis from zero,
hairline solid gridlines, >= 8 px markers with a 2 px surface ring, every point labelled
directly in text colour, a native <title> tooltip per point, and light/dark variants via
prefers-color-scheme. The Markdown table next to the chart is its table view.
"""
from html import escape

STYLE = """
<style>
  .viz-root { --surface-1: #fcfcfb; --text-primary: #0b0b0b; --text-secondary: #52514e; --text-muted: #6f6e69;
              --grid: #e6e5e1; --axis: #c9c8c2; --series-1: #2a78d6; }
  @media (prefers-color-scheme: dark) {
    .viz-root { --surface-1: #1a1a19; --text-primary: #f0efec; --text-secondary: #c3c2b7; --text-muted: #9a998f;
                --grid: #2e2e2b; --axis: #4a4a45; --series-1: #3987e5; }
  }
  .viz-root text { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
  .title { font-size: 16px; font-weight: 600; fill: var(--text-primary); }
  .subtitle { font-size: 12px; fill: var(--text-secondary); }
  .tick { font-size: 11px; fill: var(--text-muted); }
  .axis-label { font-size: 12px; fill: var(--text-secondary); }
  .point-label { font-size: 12px; fill: var(--text-primary); }
  .point-detail { font-size: 11px; fill: var(--text-secondary); }
</style>
"""


def _nice_max(value: float) -> float:
    """Smallest 'round' number (1, 2, 2.5, 4, 5, 8 x 10^n) that is >= value."""
    import math

    if value <= 0:
        return 1.0
    magnitude = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 2.5, 4, 5, 8, 10):
        if step * magnitude >= value:
            return step * magnitude
    return 10 * magnitude


def _round_intervals(maximum: float) -> int:
    """4 or 5 intervals, whichever gives a round step (1, 2, 2.5 or 5 x 10^n)."""
    import math

    for count in (4, 5):
        step = maximum / count
        mantissa = round(step / 10 ** math.floor(math.log10(step)), 6)
        if mantissa in (1, 2, 2.5, 5):
            return count
    return 4


def scatter_svg(points: list[dict], *, title: str, subtitle: str, x_label: str, y_label: str,
                x_format=lambda v: f"{v:.2f}", y_max: float = 100.0, width: int = 760, height: int = 460) -> str:
    """points: [{"label", "x", "y", "detail", "tooltip"}]; y is a percentage (0-100)."""
    left, right, top, bottom = 72, 28, 78, 60
    plot_w, plot_h = width - left - right, height - top - bottom
    x_max = _nice_max(max(point["x"] for point in points) * 1.35)  # room for labels

    x_intervals = _round_intervals(x_max)

    def sx(value):
        return left + value / x_max * plot_w

    def sy(value):
        return top + plot_h - value / y_max * plot_h

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" class="viz-root" viewBox="0 0 {width} {height}" width="100%" '
             f'role="img" aria-label="{escape(title)}">', STYLE,
             f'<rect width="{width}" height="{height}" fill="var(--surface-1)"/>',
             f'<text class="title" x="{left}" y="30">{escape(title)}</text>',
             f'<text class="subtitle" x="{left}" y="50">{escape(subtitle)}</text>']
    for tick in range(5):
        y_value = y_max * tick / 4
        y = sy(y_value)
        parts.append(f'<line x1="{left}" x2="{left + plot_w}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--grid)" stroke-width="1"/>')
        parts.append(f'<text class="tick" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{y_value:.0f}%</text>')
    for tick in range(x_intervals + 1):
        x_value = x_max * tick / x_intervals
        x = sx(x_value)
        parts.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{top + plot_h}" stroke="var(--grid)" stroke-width="1"/>')
        parts.append(f'<text class="tick" x="{x:.1f}" y="{top + plot_h + 18}" text-anchor="middle">{escape(x_format(x_value))}</text>')
    parts.append(f'<line x1="{left}" x2="{left + plot_w}" y1="{top + plot_h}" y2="{top + plot_h}" stroke="var(--axis)" stroke-width="1"/>')
    parts.append(f'<line x1="{left}" x2="{left}" y1="{top}" y2="{top + plot_h}" stroke="var(--axis)" stroke-width="1"/>')
    parts.append(f'<text class="axis-label" x="{left + plot_w / 2:.1f}" y="{height - 16}" text-anchor="middle">{escape(x_label)}</text>')
    parts.append(f'<text class="axis-label" transform="translate(18 {top + plot_h / 2:.1f}) rotate(-90)" text-anchor="middle">{escape(y_label)}</text>')
    screen = [(sx(point["x"]), sy(point["y"])) for point in points]
    boxes = []  # placed label boxes (x0, y0, x1, y1)

    def box_for(x, y, anchor, dx, dy, point):
        w = max(len(point["label"]) * 7.2, len(point["detail"]) * 6.4)
        x0 = x + dx if anchor == "start" else x + dx - w
        return (x0, y + dy - 13, x0 + w, y + dy + 19)

    def clear(box):
        x0, y0, x1, y1 = box
        inside = left <= x0 and x1 <= left + plot_w and top <= y0 and y1 <= top + plot_h
        hits_label = any(not (x1 < b[0] or b[2] < x0 or y1 < b[1] or b[3] < y0) for b in boxes)
        hits_point = any(x0 - 9 < px < x1 + 9 and y0 - 9 < py < y1 + 9 for px, py in screen)
        return inside and not hits_label and not hits_point

    for point, (x, y) in zip(points, screen):
        candidates = [("start", 12, -4), ("end", -12, -4), ("start", 12, -26), ("end", -12, -26),
                      ("start", 12, 22), ("end", -12, 22), ("start", 12, 44), ("end", -12, 44)]
        chosen = next((c for c in candidates if clear(box_for(x, y, *c, point))), candidates[0])
        anchor, dx, dy = chosen
        boxes.append(box_for(x, y, anchor, dx, dy, point))
        parts.append(f'<g><title>{escape(point["tooltip"])}</title>'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="var(--series-1)" stroke="var(--surface-1)" stroke-width="2"/>'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="14" fill="transparent"/></g>')
        parts.append(f'<text class="point-label" x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{escape(point["label"])}</text>')
        parts.append(f'<text class="point-detail" x="{x + dx:.1f}" y="{y + dy + 15:.1f}" text-anchor="{anchor}">{escape(point["detail"])}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
