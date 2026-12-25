"""Графика слайдов: фон, циферблат, кривая побед. Считаем в Python, чтобы на странице не было скриптов."""
from math import cos, pi, sin

from markupsafe import Markup, escape


def bands(kind: str, colors: tuple) -> Markup:
    if kind == "lanes":
        g = "".join(f'<rect x="{180 + i * 66}" y="{150 + i * 66}" width="1600" height="1600" rx="{200 - i * 22}" fill="var(--{colors[i % len(colors)]})"/>'
                    for i in range(6))
    else:
        g = "".join(f'<circle cx="540" cy="540" r="{460 - i * 74}" fill="var(--{colors[i % len(colors)]})"/>' for i in range(6))
    return Markup(f'<svg class="bg" viewBox="0 0 1000 1000" preserveAspectRatio="xMaxYMid meet">{g}</svg>')


def dial(d: dict) -> Markup:
    hours, hot, top = d["hours"], d["hot"], max(d["hours"])

    def at(r, h):
        a = (h / 24 - .25) * 2 * pi
        return 200 + r * cos(a), 200 + r * sin(a)

    xy = lambda r, h: "%.1f %.1f" % at(r, h)
    size = lambda n: 62 + n / top * 112
    out = ['<circle cx="200" cy="200" r="196" fill="var(--blue)"/>']
    for h, n in enumerate(hours):
        if n:
            r = size(n)
            out.append(f'<path d="M{xy(62, h + .06)}L{xy(r, h + .06)}A{r:.1f} {r:.1f} 0 0 1 {xy(r, h + .94)}L{xy(62, h + .94)}A62 62 0 0 0 {xy(62, h + .06)}" '
                       f'fill="var(--{"lime" if h in hot else "pink"})"/>')
    for h in (0, 6, 12, 18):
        x, y = at(44, h)
        out.append(f'<text x="{x:.0f}" y="{y + 6:.0f}">{h}</text>')
    # подпись выделенных часов: снаружи столбика, а если не влезает, то поверх него
    mid = hot[len(hot) // 2] + .5
    r = size(max(hours[h] for h in hot)) + 24
    inside = r > 172 and len(hot) == 1
    x, y = at(size(hours[hot[0]]) - 26 if inside else min(r, 166), mid)
    if len(hot) > 1:  # ставим рядом с последним столбиком, там обычно свободно
        x, y = at(150, hot[-1] + 1.1 if hot[0] == 0 else mid)
    fill = "var(--ink);stroke:var(--lime)" if inside else "var(--lime);stroke:var(--blue)"
    out.append(f'<text x="{x:.0f}" y="{y + 6:.0f}" style="font-size:20px;paint-order:stroke;stroke-width:6px;stroke-linejoin:round;fill:{fill}">{escape(d["label"])}</text>')
    # самый длинный кусок суток совсем без игр
    best = (0, 0)
    for s in range(24):
        k = 0
        while k < 24 and not hours[(s + k) % 24]:
            k += 1
        best = max(best, (k, -s))
    if best[0] >= 4:
        x, y = at(118, -best[1] + best[0] / 2)
        out.append(f'<text x="{x:.0f}" y="{y + 6:.0f}">сон</text>')
    return Markup(f'<svg class="dial" viewBox="0 0 400 400">{"".join(out)}</svg>')


def roll(d: dict) -> Markup:
    c, W, H = d["curve"], 390, 262
    n, hi, lo = len(c) - 1, max(c), min(c)
    X = lambda i: i / n * (W - 8) + 4
    Y = lambda v: 28 + (hi - v) / max(1, hi - lo) * (H - 80)
    zero, pts = Y(0), "L".join(f"{X(i):.1f} {Y(v):.1f}" for i, v in enumerate(c))
    area = f"M{X(0)} {zero:.1f}L{pts}L{X(n)} {zero:.1f}Z"
    out = [f'<defs><clipPath id="up"><rect width="{W}" height="{zero:.1f}"/></clipPath><clipPath id="dn"><rect y="{zero:.1f}" width="{W}" height="{H}"/></clipPath></defs>'
           f'<path d="{area}" fill="var(--lime)" clip-path="url(#up)"/><path d="{area}" fill="var(--red)" clip-path="url(#dn)"/>'
           f'<path d="M{X(0)} {zero:.1f}H{X(n)}" stroke="var(--ink)" stroke-width="2"/>'
           f'<path d="M{pts}" fill="none" stroke="var(--ink)" stroke-width="{3 if n < 700 else 2}" stroke-linejoin="round"/>']

    def label(i, text, y):
        half = len(text) * 4
        x = min(max(X(i), half), W - half)
        out.append(f'<circle cx="{X(i):.1f}" cy="{Y(c[i]):.1f}" r="7" fill="var(--ink)"/>'
                   f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle">{escape(text)}</text>')

    for i, text in d["points"]:
        label(i, text, Y(c[i]) - 14 if c[i] > 0 else Y(c[i]) + 26)
    if all(X(n) - X(i) > 60 for i, _ in d["points"]):
        recent = c[-max(3, n // 12):]
        above = c[-1] >= sum(recent) / len(recent)      # кривая пришла снизу, значит подпись сверху
        y = Y(c[-1]) + (-16 if above else 28)
        if abs(y - 5 - zero) < 14:                       # не наезжаем на ось
            y = zero - 10 if above else zero + 24
        label(n, f"{c[-1]:+d}".replace("-", "−"), y)
    last = -99
    for i, name in d["marks"]:
        x = min(X(i), W - 26)
        if x - last >= 40:
            out.append(f'<text x="{x:.1f}" y="{H - 4}">{name}</text>')
            last = x
    return Markup(f'<svg class="roll" viewBox="0 0 {W} {H}">{"".join(out)}</svg>')
