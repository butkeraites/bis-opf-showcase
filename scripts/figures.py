"""Render every data figure as a brand-styled, self-contained SVG from results/.

Hand-built SVG (not a plotting library) so the marks, palette, and type match
the BIS design system exactly and inline cleanly into the page. Dark-only, to
match the artifact; backgrounds are transparent so the page surface shows
through. Every figure is a pure function of results/ — `make figures` after
`make results` regenerates all of them.

Palette (BIS tokens; categorical set validated with the dataviz skill):
  accent  #5b9bff (DC / flow)   accent-2 #34e0c0 (AC / low price)
  brand-2 #ff8a4c (SOC)         brand    #ff4757 (violation / high price)
  line #21304b (grid)           muted #808faa (axis text)
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

# ---- brand tokens ----
BG = "#0c1322"
SURFACE = "#16203a"
LINE = "#21304b"
LINE2 = "#2c3d5c"
TEXT = "#eef2fb"
DIM = "#b3c0d8"
MUTED = "#808faa"
BRAND = "#ff4757"
ACCENT = "#5b9bff"
ACCENT2 = "#34e0c0"
BRAND2 = "#ff8a4c"
GOOD = "#2fd39a"
MONO = "ui-monospace,'SF Mono',Menlo,monospace"

SERIES = {"dc": ACCENT, "ac": ACCENT2, "socp": BRAND2}
SERIES_LABEL = {"dc": "DC", "ac": "AC", "socp": "SOC"}


# ============================================================ svg helpers ====
def load(name: str) -> dict:
    return json.loads((RESULTS / name).read_text())


def esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def txt(x, y, s, size=11, fill=MUTED, anchor="middle", weight=400, mono=True, rot=None):
    fam = MONO if mono else "system-ui,sans-serif"
    tr = f' transform="rotate({rot} {x} {y})"' if rot is not None else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}" font-weight="{weight}"{tr}>{esc(s)}</text>')


def line(x1, y1, x2, y2, stroke=LINE, w=1, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{w}"{d}/>'


def rect(x, y, w, h, fill, rx=2, opacity=1.0, stroke=None, sw=0):
    s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" opacity="{opacity}"{s}/>'


def circle(cx, cy, r, fill, stroke=None, sw=0):
    s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}"{s}/>'


def svg(w, h, body, title=""):
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" '
            f'role="img" aria-label="{esc(title)}" font-family="{MONO}">\n{body}\n</svg>')


def lerp_hex(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ar, ag, ab = int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16)
    br, bg, bb = int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16)
    return "#%02x%02x%02x" % (round(ar + (br - ar) * t), round(ag + (bg - ag) * t),
                              round(ab + (bb - ab) * t))


def legend(x, y, items):
    """items: list of (label, color). Horizontal legend row."""
    out, cx = [], x
    for lab, col in items:
        out.append(rect(cx, y - 8, 12, 12, col, rx=3))
        out.append(txt(cx + 18, y + 2, lab, size=11, fill=DIM, anchor="start"))
        cx += 26 + len(lab) * 7.2
    return "".join(out)


# ============================================================ figures ========
def fig_network_case14() -> str:
    W, H = 720, 500
    ac = load("case14_ac.json")
    coords = json.loads((FIGURES / "case14_layout.json").read_text())["coords"]
    lmp = {int(r["bus"]): r["lmp"] for r in ac["lmps"]}
    gen_buses = {int(r["gen_bus"]) for r in ac["dispatch"]}
    flows = ac["flows"]

    xs = [c[0] for c in coords.values()]
    ys = [c[1] for c in coords.values()]
    pad, top = 60, 40
    sx = lambda x: pad + (x - min(xs)) / (max(xs) - min(xs)) * (W - 2 * pad)
    sy = lambda y: H - 70 - (y - min(ys)) / (max(ys) - min(ys)) * (H - top - 110)

    lo, hi = min(lmp.values()), max(lmp.values())
    body = []
    # edges: width by loading, color blue (flow); red if binding
    fmax = max(f["loading"] for f in flows)
    for f in flows:
        a, b = coords[str(f["f_bus"])], coords[str(f["t_bus"])]
        binding = f["loading"] >= 0.99
        col = BRAND if binding else LINE2
        w = 1.5 + 5 * (f["loading"] / fmax)
        body.append(line(sx(a[0]), sy(a[1]), sx(b[0]), sy(b[1]), stroke=col, w=w))
    # nodes: color by LMP on a teal->amber ramp (red is reserved for violations);
    # the LMP spread is under $1.30, so print each value — colour alone can't carry it.
    for bus, (x, y) in coords.items():
        bus = int(bus)
        t = (lmp[bus] - lo) / (hi - lo) if hi > lo else 0.5
        col = lerp_hex(ACCENT2, BRAND2, t)
        cx, cy = sx(x), sy(y)
        if bus in gen_buses:
            body.append(rect(cx - 9, cy - 9, 18, 18, col, rx=3, stroke=TEXT, sw=1.5))
        else:
            body.append(circle(cx, cy, 8, col, stroke=BG, sw=1.5))
        body.append(txt(cx, cy - 13, bus, size=10, fill=DIM))
        body.append(txt(cx, cy + 20, f"{lmp[bus]:.1f}", size=8, fill=MUTED))
    # legend: LMP colorbar
    bx, by, bw = pad, H - 40, 200
    for i in range(bw):
        body.append(line(bx + i, by, bx + i, by + 10, stroke=lerp_hex(ACCENT2, BRAND2, i / bw), w=1))
    body.append(txt(bx, by + 26, f"{lo:.1f}", size=10, fill=MUTED, anchor="start"))
    body.append(txt(bx + bw, by + 26, f"{hi:.1f} $/MWh (LMP)", size=10, fill=MUTED, anchor="end"))
    body.append(rect(W - 210, H - 46, 12, 12, MUTED, rx=3))
    body.append(txt(W - 192, H - 36, "■ generator   ● load bus", size=11, fill=DIM, anchor="start"))
    body.append(txt(W - 210, H - 20, "edge width ∝ AC loading", size=10, fill=MUTED, anchor="start"))
    return svg(W, H, "".join(body), "IEEE 14-bus AC-OPF: nodal prices and flows")


def _axes(W, H, ml, mr, mt, mb):
    """Return (plot box, x-scale-factory)."""
    x0, x1 = ml, W - mr
    y0, y1 = H - mb, mt
    return x0, x1, y0, y1


def fig_dc_misses_loading() -> str:
    """case118 branch loadings under the DC dispatch checked in AC power flow."""
    W, H = 760, 420
    v = load("violations.json")["case118"]
    rows = sorted(v["per_branch"], key=lambda r: -r["loading_pct"])[:26]
    ml, mr, mt, mb = 44, 16, 30, 64
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    ymax = max(120, max(r["loading_pct"] for r in rows) + 8)
    sy = lambda val: y0 - (val / ymax) * (y0 - y1)
    n = len(rows)
    bw = (x1 - x0) / n * 0.7
    step = (x1 - x0) / n
    body = []
    for gy in (0, 25, 50, 75, 100):
        body.append(line(x0, sy(gy), x1, sy(gy), stroke=LINE, w=1))
        body.append(txt(x0 - 6, sy(gy) + 3, gy, size=10, anchor="end"))
    # 100% rating line
    body.append(line(x0, sy(100), x1, sy(100), stroke=BRAND, w=1.5, dash="5 4"))
    body.append(txt(x1, sy(100) - 5, "rating 100%", size=10, fill=BRAND, anchor="end"))
    for i, r in enumerate(rows):
        cx = x0 + i * step + step / 2
        over = r["loading_pct"] > 100
        col = BRAND if over else ACCENT
        top = sy(r["loading_pct"])
        body.append(rect(cx - bw / 2, top, bw, y0 - top, col, rx=2))
        if over:
            body.append(txt(cx, top - 4, f'{r["loading_pct"]:.0f}', size=9, fill=BRAND))
        body.append(txt(cx, y0 + 12, f'{r["f_bus"]}-{r["t_bus"]}', size=7.5, fill=MUTED, rot=90))
    body.append(txt(ml, mt - 12, "AC loading of the DC dispatch (% of rating)  —  case118", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt((x0 + x1) / 2, H - 6, "branch (from-to), sorted by loading", size=10, fill=MUTED))
    return svg(W, H, "".join(body), "What DC misses: case118 branch overloads")


def fig_dc_misses_voltage() -> str:
    """case57 bus voltages under the DC dispatch in AC power flow, vs the band."""
    W, H = 760, 360
    v = load("violations.json")["case57"]
    rows = v["per_bus_v"]
    vmin, vmax = v["vmin"], v["vmax"]
    ml, mr, mt, mb = 48, 16, 30, 40
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    lo, hi = 0.90, 1.10
    sy = lambda val: y0 - (val - lo) / (hi - lo) * (y0 - y1)
    n = len(rows)
    step = (x1 - x0) / n
    body = []
    # voltage band
    body.append(rect(x0, sy(vmax), x1 - x0, sy(vmin) - sy(vmax), GOOD, rx=0, opacity=0.10))
    body.append(line(x0, sy(vmin), x1, sy(vmin), stroke=GOOD, w=1, dash="4 4"))
    body.append(line(x0, sy(vmax), x1, sy(vmax), stroke=GOOD, w=1, dash="4 4"))
    for val in (0.90, 0.95, 1.00, 1.05, 1.10):
        body.append(txt(x0 - 6, sy(val) + 3, f"{val:.2f}", size=10, anchor="end"))
    body.append(txt(x1, sy(vmin) - 4, f"Vmin {vmin}", size=9, fill=GOOD, anchor="end"))
    body.append(txt(x1, sy(vmax) + 12, f"Vmax {vmax}", size=9, fill=GOOD, anchor="end"))
    for i, r in enumerate(rows):
        cx = x0 + i * step + step / 2
        out = r["v"] < vmin - 1e-6 or r["v"] > vmax + 1e-6
        body.append(circle(cx, sy(r["v"]), 3.2, BRAND if out else ACCENT))
    body.append(txt(ml, mt - 12, "AC bus voltages of the DC dispatch (p.u.)  —  case57", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt((x0 + x1) / 2, H - 6, "bus  (red = outside operating band)", size=10, fill=MUTED))
    return svg(W, H, "".join(body), "What DC misses: case57 voltage violations")


def fig_lmp_hist_case118() -> str:
    W, H = 720, 380
    ac = [r["lmp"] for r in load("case118_ac.json")["lmps"]]
    dc = [r["lmp"] for r in load("case118_dc.json")["lmps"]]
    ml, mr, mt, mb = 44, 16, 34, 46
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    allv = ac + dc
    lo, hi = min(allv), max(allv)
    nb = 26
    bw = (hi - lo) / nb
    def hist(vals):
        h = [0] * nb
        for val in vals:
            k = min(nb - 1, int((val - lo) / bw))
            h[k] += 1
        return h
    hac, hdc = hist(ac), hist(dc)
    ymax = max(max(hac), max(hdc)) + 1
    sy = lambda c: y0 - c / ymax * (y0 - y1)
    sx = lambda val: x0 + (val - lo) / (hi - lo) * (x1 - x0)
    body = []
    for gy in range(0, ymax + 1, max(1, ymax // 4)):
        body.append(line(x0, sy(gy), x1, sy(gy), stroke=LINE, w=1))
        body.append(txt(x0 - 6, sy(gy) + 3, gy, size=10, anchor="end"))
    step = (x1 - x0) / nb
    for i in range(nb):
        cx = x0 + i * step
        body.append(rect(cx + 1, sy(hdc[i]), step - 2, y0 - sy(hdc[i]), ACCENT, rx=2, opacity=0.45))
    for i in range(nb):
        cx = x0 + i * step
        body.append(rect(cx + step * 0.28, sy(hac[i]), step * 0.44, y0 - sy(hac[i]), ACCENT2, rx=2))
    for val in (lo, (lo + hi) / 2, hi):
        body.append(txt(sx(val), y0 + 14, f"{val:.1f}", size=10))
    body.append(txt(ml, mt - 14, "Nodal price distribution — case118 (count of buses)", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt((x0 + x1) / 2, H - 6, "LMP ($/MWh)", size=10, fill=MUTED))
    body.append(legend(x1 - 200, mt - 6, [("AC LMP", ACCENT2), ("DC LMP", ACCENT)]))
    return svg(W, H, "".join(body), "case118 LMP distribution, AC vs DC")


def fig_solvetime() -> str:
    W, H = 640, 400
    rows = list(csv.DictReader((RESULTS / "summary.csv").open()))
    buses = {"case14": 14, "case30": 30, "case57": 57, "case118": 118}
    data = {}
    for r in rows:
        data.setdefault(r["kind"], []).append((buses[r["case"]], float(r["wall_time_s"])))
    ml, mr, mt, mb = 54, 20, 34, 48
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    # log scales
    tmin = min(t for pts in data.values() for _, t in pts)
    tmax = max(t for pts in data.values() for _, t in pts)
    lymin, lymax = math.log10(tmin) - 0.15, math.log10(tmax) + 0.15
    lxmin, lxmax = math.log10(14), math.log10(118)
    sx = lambda b: x0 + (math.log10(b) - lxmin) / (lxmax - lxmin) * (x1 - x0)
    sy = lambda t: y0 - (math.log10(t) - lymin) / (lymax - lymin) * (y0 - y1)
    body = []
    for e in range(int(math.floor(lymin)), int(math.ceil(lymax)) + 1):
        yv = 10 ** e
        gy = sy(yv)
        if gy < y1 - 0.5 or gy > y0 + 0.5:  # keep gridlines/labels inside the frame
            continue
        body.append(line(x0, gy, x1, gy, stroke=LINE, w=1))
        body.append(txt(x0 - 8, gy + 3, f"{yv:g}", size=10, anchor="end"))
    for b in (14, 30, 57, 118):
        body.append(txt(sx(b), y0 + 14, b, size=10))
    for kind, pts in data.items():
        pts = sorted(pts)
        d = " ".join(f"{sx(b):.1f},{sy(t):.1f}" for b, t in pts)
        body.append(f'<polyline points="{d}" fill="none" stroke="{SERIES[kind]}" stroke-width="2"/>')
        for b, t in pts:
            body.append(circle(sx(b), sy(t), 3.5, SERIES[kind]))
    body.append(txt(ml, mt - 14, "Solve time vs system size (log-log)", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt((x0 + x1) / 2, H - 6, "buses", size=10, fill=MUTED))
    body.append(txt(18, (y0 + y1) / 2, "wall time (s)", size=10, fill=MUTED, rot=-90))
    body.append(legend(x1 - 190, mt - 6, [(SERIES_LABEL[k], SERIES[k]) for k in ("dc", "ac", "socp")]))
    return svg(W, H, "".join(body), "Solve time versus system size")


def fig_bound() -> str:
    """SOC vs AC per case, normalised so AC = 100%; gap labeled."""
    W, H = 640, 380
    repro = load("reproduction.json")
    cases = ["case14", "case30", "case57", "case118"]
    ml, mr, mt, mb = 44, 16, 34, 52
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    lo = 78
    sy = lambda pct: y0 - (pct - lo) / (100 - lo) * (y0 - y1)
    body = []
    for gy in (80, 85, 90, 95, 100):
        body.append(line(x0, sy(gy), x1, sy(gy), stroke=LINE, w=1))
        body.append(txt(x0 - 6, sy(gy) + 3, f"{gy}%", size=10, anchor="end"))
    gw = (x1 - x0) / len(cases)
    for i, c in enumerate(cases):
        r = repro[c]
        soc_pct = 100 * r["soc_obj"] / r["ac_obj"]
        cx = x0 + i * gw + gw / 2
        body.append(rect(cx - 26, sy(100), 22, y0 - sy(100), ACCENT2, rx=2))  # AC = 100
        body.append(rect(cx + 4, sy(max(soc_pct, lo)), 22, y0 - sy(max(soc_pct, lo)), BRAND2, rx=2))
        body.append(txt(cx, y0 + 14, c.replace("case", ""), size=10))
        body.append(txt(cx, y1 - 4, f'{r["soc_gap_pct"]:.2f}% gap', size=9.5, fill=DIM))
    body.append(txt(ml, mt - 14, "SOC lower bound as % of AC objective (gap labeled)", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt((x0 + x1) / 2, H - 6, "case (IEEE bus count)", size=10, fill=MUTED))
    body.append(legend(x1 - 180, mt - 6, [("AC", ACCENT2), ("SOC bound", BRAND2)]))
    return svg(W, H, "".join(body), "SOC relaxation bound vs AC objective")


def fig_sensitivity() -> str:
    W, H = 560, 380
    s = load("sensitivity.json")
    ml, mr, mt, mb = 48, 16, 48, 56
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    vals = [s["lmp_from_before"], s["lmp_to_before"], s["lmp_from_after"], s["lmp_to_after"]]
    ymax = max(vals) * 1.15
    sy = lambda v: y0 - v / ymax * (y0 - y1)
    body = []
    for gy in range(0, int(ymax) + 1, max(5, int(ymax) // 5)):
        body.append(line(x0, sy(gy), x1, sy(gy), stroke=LINE, w=1))
        body.append(txt(x0 - 6, sy(gy) + 3, gy, size=10, anchor="end"))
    groups = [("before", s["lmp_from_before"], s["lmp_to_before"]),
              ("after derate", s["lmp_from_after"], s["lmp_to_after"])]
    gw = (x1 - x0) / len(groups)
    fb, tb = s["f_bus"], s["t_bus"]
    for i, (lab, vf, vt) in enumerate(groups):
        cx = x0 + i * gw + gw / 2
        body.append(rect(cx - 30, sy(vf), 26, y0 - sy(vf), ACCENT, rx=2))
        body.append(rect(cx + 4, sy(vt), 26, y0 - sy(vt), BRAND, rx=2))
        body.append(txt(cx - 17, sy(vf) - 5, f"{vf:.1f}", size=9.5, fill=DIM))
        body.append(txt(cx + 17, sy(vt) - 5, f"{vt:.1f}", size=9.5, fill=DIM))
        body.append(txt(cx, y0 + 14, lab, size=10))
    body.append(txt(ml, mt - 26, f"LMP across line {fb}–{tb}, before vs after a {s['derate_pct']:.0f}% derate", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt(ml, mt - 10, f"cost {s['cost_before']:.0f} → {s['cost_after']:.0f} $/h", size=10.5, fill=MUTED, anchor="start"))
    body.append(txt(18, (y0 + y1) / 2, "LMP ($/MWh)", size=10, fill=MUTED, rot=-90))
    body.append(legend(x1 - 200, H - 14, [(f"bus {fb} (from)", ACCENT), (f"bus {tb} (to)", BRAND)]))
    return svg(W, H, "".join(body), "Sensitivity: LMP separation across a congested line")


def fig_voltage_profile_case14() -> str:
    W, H = 720, 340
    ac = load("case14_ac.json")
    volts = sorted(ac["voltages"], key=lambda r: r["bus"])
    ml, mr, mt, mb = 48, 16, 30, 40
    x0, x1, y0, y1 = _axes(W, H, ml, mr, mt, mb)
    vmin, vmax = 0.94, 1.06
    lo, hi = 0.92, 1.08
    sy = lambda v: y0 - (v - lo) / (hi - lo) * (y0 - y1)
    n = len(volts)
    step = (x1 - x0) / n
    body = []
    body.append(rect(x0, sy(vmax), x1 - x0, sy(vmin) - sy(vmax), GOOD, rx=0, opacity=0.10))
    body.append(line(x0, sy(vmin), x1, sy(vmin), stroke=GOOD, w=1, dash="4 4"))
    body.append(line(x0, sy(vmax), x1, sy(vmax), stroke=GOOD, w=1, dash="4 4"))
    for val in (0.94, 0.98, 1.02, 1.06):
        body.append(txt(x0 - 6, sy(val) + 3, f"{val:.2f}", size=10, anchor="end"))
    for i, r in enumerate(volts):
        cx = x0 + i * step + step / 2
        at_max = r["V"] >= vmax - 1e-4
        col = BRAND if at_max else ACCENT2
        top = sy(r["V"])
        body.append(rect(cx - step * 0.3, top, step * 0.6, y0 - top, col, rx=2))
        body.append(txt(cx, y0 + 12, r["bus"], size=8.5, fill=MUTED))
    body.append(txt(ml, mt - 12, "AC-OPF voltage profile — case14 (red = at Vmax)", size=12, fill=TEXT, anchor="start", weight=600))
    body.append(txt((x0 + x1) / 2, H - 4, "bus", size=10, fill=MUTED))
    return svg(W, H, "".join(body), "case14 AC voltage profile")


FIGS = {
    "network_case14": fig_network_case14,
    "dc_misses_loading": fig_dc_misses_loading,
    "dc_misses_voltage": fig_dc_misses_voltage,
    "lmp_hist_case118": fig_lmp_hist_case118,
    "solvetime": fig_solvetime,
    "bound": fig_bound,
    "sensitivity": fig_sensitivity,
    "voltage_profile_case14": fig_voltage_profile_case14,
}


def main() -> None:
    FIGURES.mkdir(exist_ok=True)
    for name, fn in FIGS.items():
        try:
            (FIGURES / f"{name}.svg").write_text(fn())
            print(f"  figures/{name}.svg")
        except Exception as e:
            print(f"  [skip] {name}: {e}")


if __name__ == "__main__":
    main()
