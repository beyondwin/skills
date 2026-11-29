"""Small inline-SVG chart helpers for the report. Colors come from CSS variables so both themes work."""
import html

ARM_LABEL = {"A": "A 스킬 없음", "B": "B into 원본", "C": "C into 최소 수정", "D": "D 의도 중심", "D2": "D2 의도 중심 수정판",
             "E": "E how-it-works", "F": "F CLAUDE.md 다섯 줄"}
ARM_VAR = {"A": "--arm-a", "B": "--arm-b", "C": "--arm-c", "D": "--arm-d", "D2": "--arm-d2", "E": "--arm-e", "F": "--arm-f"}


def esc(s):
    return html.escape(str(s))


def hbar(items, lo=0.0, hi=1.0, fmt="{:.2f}", width=640, row=30, title=""):
    """items: [(arm, value, se or None, note)] -> horizontal bars with error whiskers."""
    left, right = 170, 70
    plot = width - left - right
    h = row * len(items) + 40
    x = lambda v: left + (v - lo) / (hi - lo) * plot
    out = [f'<svg viewBox="0 0 {width} {h}" role="img" aria-label="{esc(title)}" class="chart">']
    for t in [lo + (hi - lo) * i / 4 for i in range(5)]:
        out.append(f'<line x1="{x(t):.1f}" y1="8" x2="{x(t):.1f}" y2="{h - 24}" class="grid"/>')
        out.append(f'<text x="{x(t):.1f}" y="{h - 8}" class="tick" text-anchor="middle">{fmt.format(t)}</text>')
    for i, (arm, v, se, note) in enumerate(items):
        y = 12 + i * row
        out.append(f'<text x="{left - 8}" y="{y + 14}" class="lab" text-anchor="end">{esc(ARM_LABEL.get(arm, arm))}</text>')
        if v is None:
            continue
        out.append(f'<rect x="{left}" y="{y + 3}" width="{max(1, x(v) - left):.1f}" height="{row - 12}" rx="3" style="fill:var({ARM_VAR.get(arm, "--accent")})"/>')
        if se:
            out.append(f'<line x1="{x(v - se):.1f}" y1="{y + row / 2 - 1}" x2="{x(v + se):.1f}" y2="{y + row / 2 - 1}" class="whisk"/>')
        out.append(f'<text x="{x(v) + (se and (x(v + se) - x(v)) or 0) + 6:.1f}" y="{y + 15}" class="val">{fmt.format(v)}{esc(note or "")}</text>')
    out.append("</svg>")
    return "".join(out)


def stack(rows, width=640, row=34, title=""):
    """rows: [(label, [(part_label, count, cssvar)], total)] -> 100% stacked bars."""
    left, right = 150, 16
    plot = width - left - right
    h = row * len(rows) + 16
    out = [f'<svg viewBox="0 0 {width} {h}" role="img" aria-label="{esc(title)}" class="chart">']
    for i, (label, parts, total) in enumerate(rows):
        y = 8 + i * row
        out.append(f'<text x="{left - 8}" y="{y + 17}" class="lab" text-anchor="end">{esc(label)}</text>')
        cx = left
        for pl, c, var in parts:
            if not total or not c:
                continue
            w = plot * c / total
            out.append(f'<rect x="{cx:.1f}" y="{y + 3}" width="{w:.1f}" height="{row - 12}" style="fill:var({var})"/>')
            if w > 26:
                out.append(f'<text x="{cx + w / 2:.1f}" y="{y + 18}" class="inbar" text-anchor="middle">{esc(pl)} {c}</text>')
            cx += w
    out.append("</svg>")
    return "".join(out)


def heat(cases, arms, val, lo=0.4, hi=1.0, fmt="{:.2f}", title=""):
    """HTML table heatmap; val(case, arm) -> float or None."""
    out = [f'<div class="scroll"><table class="heat" aria-label="{esc(title)}"><thead><tr><th></th>']
    out += [f"<th>{esc(a)}</th>" for a in arms]
    out.append("</tr></thead><tbody>")
    for c in cases:
        out.append(f"<tr><th>{esc(c)}</th>")
        for a in arms:
            v = val(c, a)
            if v is None:
                out.append('<td class="na">–</td>')
                continue
            t = max(0.0, min(1.0, (v - lo) / (hi - lo)))
            out.append(f'<td style="--t:{t:.2f}">{fmt.format(v)}</td>')
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def scatter(points, xlab, ylab, xlo, xhi, ylo, yhi, width=640, height=320, title=""):
    """points: [(arm, x, y)]"""
    l, r, t, b = 60, 20, 16, 44
    X = lambda v: l + (v - xlo) / (xhi - xlo) * (width - l - r)
    Y = lambda v: height - b - (v - ylo) / (yhi - ylo) * (height - t - b)
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}" class="chart">']
    for i in range(5):
        xv = xlo + (xhi - xlo) * i / 4
        yv = ylo + (yhi - ylo) * i / 4
        out.append(f'<line x1="{X(xv):.1f}" y1="{t}" x2="{X(xv):.1f}" y2="{height - b}" class="grid"/>')
        out.append(f'<text x="{X(xv):.1f}" y="{height - b + 16}" class="tick" text-anchor="middle">{xv:.2f}</text>')
        out.append(f'<line x1="{l}" y1="{Y(yv):.1f}" x2="{width - r}" y2="{Y(yv):.1f}" class="grid"/>')
        out.append(f'<text x="{l - 6}" y="{Y(yv) + 4:.1f}" class="tick" text-anchor="end">{yv:.2f}</text>')
    out.append(f'<text x="{(l + width - r) / 2}" y="{height - 6}" class="axis" text-anchor="middle">{esc(xlab)}</text>')
    out.append(f'<text x="14" y="{(t + height - b) / 2}" class="axis" text-anchor="middle" transform="rotate(-90 14 {(t + height - b) / 2})">{esc(ylab)}</text>')
    for arm, xv, yv in points:
        out.append(f'<circle cx="{X(xv):.1f}" cy="{Y(yv):.1f}" r="7" style="fill:var({ARM_VAR.get(arm, "--accent")})"/>')
        out.append(f'<text x="{X(xv) + 10:.1f}" y="{Y(yv) + 4:.1f}" class="val">{esc(arm)}</text>')
    out.append("</svg>")
    return "".join(out)
