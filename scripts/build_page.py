"""Assemble page/index.html from page/template.html + figures/ + results/.

Every figure is inlined from figures/*.svg; every table and inline number is
generated from results/*.json — so nothing on the page can drift from the solve.
Emits two files:
  page/index.html    a full standalone document (renders offline)
  page/artifact.html  body-only (title + style + body) for publishing as an Artifact
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
PAGE = ROOT / "page"

CASE_META = {
    "case14": ("IEEE 14", "pglib_opf_case14_ieee.m"),
    "case30": ("IEEE 30", "pglib_opf_case30_ieee.m"),
    "case57": ("IEEE 57", "pglib_opf_case57_ieee.m"),
    "case118": ("IEEE 118", "pglib_opf_case118_ieee.m"),
}
CASES = list(CASE_META)


def load(name):
    return json.loads((RESULTS / name).read_text())


def num(x, d=2, thousands=True):
    s = f"{x:,.{d}f}" if thousands else f"{x:.{d}f}"
    return s


def sci(x):
    return f"{x:.1e}".replace("e-0", "e-").replace("e+0", "e+")


def dot(color):
    return f'<span class="dot" style="background:{color}"></span>'


# ---------------------------------------------------------------- tables ----
def t_inventory():
    repro = load("reproduction.json")
    rows = "".join(
        f"<tr><td>{CASE_META[c][0]}</td><td class=n>{repro[c]['buses']}</td>"
        f"<td class=n>{repro[c]['branches']}</td><td class=n>{repro[c]['gens']}</td>"
        f"<td class=file>{CASE_META[c][1]}</td><td>PGLib v21.07 · CC-BY-4.0</td></tr>"
        for c in CASES if c in repro
    )
    return ("<table><thead><tr><th>Case</th><th class=n>Buses</th><th class=n>Branches</th>"
            "<th class=n>Gens</th><th>Source file</th><th>License</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def t_reproduction():
    repro = load("reproduction.json")
    rows = ""
    for c in CASES:
        if c not in repro:
            continue
        r = repro[c]
        rows += (
            f"<tr><td>{CASE_META[c][0]}</td>"
            f"<td class=n>{num(r['dc_obj'])}</td><td class=n>{num(r['dc_base'])}</td>"
            f"<td class=n>{sci(r['dc_relerr'])}</td>"
            f"<td class=n>{num(r['ac_obj'])}</td><td class=n>{num(r['ac_base'])}</td>"
            f"<td class=n>{sci(r['ac_relerr'])}</td>"
            f"<td class=n>{num(r['soc_gap_pct'])}%</td><td class=n>{num(r['soc_gap_base'])}%</td></tr>"
        )
    return ("<table><thead><tr><th>Case</th><th class=n>DC $/h</th><th class=n>PGLib DC</th>"
            "<th class=n>rel.err</th><th class=n>AC $/h</th><th class=n>PGLib AC</th>"
            "<th class=n>rel.err</th><th class=n>SOC gap</th><th class=n>PGLib gap</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>")


def t_feasibility():
    feas = load("feasibility.json")
    rows = ""
    for c in CASES:
        if c not in feas:
            continue
        f = feas[c]
        b = f["binding"]
        vcount = b["v_lower"] + b["v_upper"]
        th = f'{dot("#ff4757") if b["thermal"] else ""}{b["thermal"]}'
        rows += (
            f"<tr><td>{CASE_META[c][0]}</td>"
            f"<td class=n>{sci(f['max_p_mismatch'])}</td><td class=n>{sci(f['max_q_mismatch'])}</td>"
            f"<td class=n>{th}</td><td class=n>{vcount}</td><td class=n>{b['angle']}</td></tr>"
        )
    return ("<table><thead><tr><th>Case</th><th class=n>max ΔP (p.u.)</th>"
            "<th class=n>max ΔQ (p.u.)</th><th class=n>binding thermal</th>"
            "<th class=n>binding V</th><th class=n>binding angle</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def t_solvetime():
    rows = list(csv.DictReader((RESULTS / "summary.csv").open()))
    order = {"dc": 0, "ac": 1, "socp": 2}
    rows.sort(key=lambda r: (CASES.index(r["case"]), order[r["kind"]]))
    label = {"dc": "DC", "ac": "AC", "socp": "SOC"}
    body = ""
    for r in rows:
        nz = "—" if r["jac_nonzeros"] == "-1" else f"{int(r['jac_nonzeros']):,}"
        body += (
            f"<tr><td>{CASE_META[r['case']][0]}</td><td>{label[r['kind']]}</td>"
            f"<td>{r['solver'].upper()}</td>"
            f"<td class=n>{int(r['n_vars']):,}</td><td class=n>{int(r['n_cons']):,}</td>"
            f"<td class=n>{nz}</td><td class=n>{r['iterations']}</td>"
            f"<td class=n>{float(r['wall_time_s'])*1000:.0f}</td><td>{r['start']}</td></tr>"
        )
    return ("<table><thead><tr><th>Case</th><th>Model</th><th>Solver</th><th class=n>vars</th>"
            "<th class=n>cons</th><th class=n>Jac nnz</th><th class=n>iters</th>"
            "<th class=n>ms</th><th>start</th></tr></thead>"
            f"<tbody>{body}</tbody></table>")


def t_violations():
    v = load("violations.json")
    rows = ""
    for c in CASES:
        if c not in v:
            continue
        d = v[c]
        over = f'{dot("#ff4757") if d["n_branch_over"] else ""}{d["n_branch_over"]}'
        vout = f'{dot("#ff4757") if d["n_bus_v_out"] else ""}{d["n_bus_v_out"]}'
        rows += (
            f"<tr><td>{CASE_META[c][0]}</td><td class=n>{over}</td>"
            f"<td class=n>{num(d['worst_loading_pct'],1)}%</td>"
            f"<td class=n>{vout}</td><td class=n>{num(d['worst_v_low'],3)}</td>"
            f"<td class=n>{num(d['worst_v_high'],3)}</td></tr>"
        )
    return ("<table><thead><tr><th>Case</th><th class=n>branches&nbsp;&gt;&nbsp;rating</th>"
            "<th class=n>worst loading</th><th class=n>buses out of V-band</th>"
            "<th class=n>min V</th><th class=n>max V</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def t_dispatch14():
    ac = load("case14_ac.json")
    base = 100.0
    rows = ""
    for r in sorted(ac["dispatch"], key=lambda x: x["gen"]):
        atbound = abs(r["p"] - r["Pmax"]) < 1e-4 and r["Pmax"] > 0
        pn = f'{dot("#ff8a4c") if atbound else ""}{num(r["p"]*base,1)}'
        rows += (
            f"<tr><td class=n>{r['gen']}</td><td class=n>{r['gen_bus']}</td>"
            f"<td class=n>{num(r['Pmin']*base,0)}</td><td class=n>{pn}</td>"
            f"<td class=n>{num(r['Pmax']*base,0)}</td>"
            f"<td class=n>{num(r['q']*base,1)}</td></tr>"
        )
    return ("<table><thead><tr><th class=n>gen</th><th class=n>bus</th><th class=n>Pmin MW</th>"
            "<th class=n>P MW</th><th class=n>Pmax MW</th><th class=n>Q MVAr</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>")


def t_solverconfig():
    cfg = load("solver_config.json")
    s = cfg["solvers"]
    rows = (
        f"<tr><td>DC-OPF</td><td>convex QP / LP</td><td>{s['dc']['name']}</td>"
        f"<td class=file>{s['dc']['options']}</td><td>flat</td></tr>"
        f"<tr><td>AC-OPF</td><td>nonconvex NLP</td><td>{s['ac']['name']} · {s['ac']['linear_solver']}</td>"
        f"<td class=file>{s['ac']['options']}</td><td>{s['ac']['start']}</td></tr>"
        f"<tr><td>SOC bound</td><td>convex NLP</td><td>{s['socp']['name']}</td>"
        f"<td class=file>{s['socp']['options']}</td><td>flat</td></tr>"
    )
    foot = (f"<p class=meta>Modules: {', '.join(cfg['modules'])} · Python {cfg['python']} · "
            f"{cfg['platform']}</p>")
    return ("<table><thead><tr><th>Model</th><th>Class</th><th>Solver</th><th>Key options</th>"
            f"<th>Start</th></tr></thead><tbody>{rows}</tbody></table>{foot}")


def t_methodtransfer():
    rows = [
        ("1 · Framing", "Fleet-size &amp; routing decision for a large agricultural producer — the decision was fleet size, not “optimize logistics.”", "Choose the decision variables: real/reactive dispatch and voltage set-points, not “run the grid better.”"),
        ("2 · Formulation", "Robust-optimization method (SIROM) published in <em>Expert Systems with Applications</em>.", "Full polar AC model with taps, shifts, charging, and both-end thermal limits; uncertainty named as an extension."),
        ("3 · Modeling", "Workforce scheduling via column generation on CPLEX.", "Model / data separation in AMPL; <code>check</code> guards; amplpy driver, not IDE scripts."),
        ("4 · Solver", "Heuristic-vs-exact choices on a 40,000+ location routing engine.", "Convexity first: HiGHS QP for DC, IPOPT NLP for AC, SOC for the bound."),
        ("5 · Validation", "SIROM matched or beat literature methods in 92.5% of benchmark cases.", "Reproduce the AC baseline to &le;1e-5, then check the answer against independent AC physics."),
        ("6 · Production", "5-day → 5-minute model deployment at an insurer; ~$60K/mo saved by an in-house distance service.", "Containerized amplpy service, solve budgets, <code>solve_result</code> as a first-class status."),
        ("7 · Handoff", "Left a team of five owning the tooling (bugs −50%, velocity doubled).", "Repo, model docs, reference tests, runbook — the customer owns and runs it."),
    ]
    body = "".join(
        f"<tr><td class=stage>{s}</td><td>{a}</td><td>{b}</td></tr>" for s, a, b in rows
    )
    return ("<table class=transfer><thead><tr><th>Stage</th>"
            "<th>On a delivered BIS engagement (real)</th><th>On OPF (this page)</th>"
            f"</tr></thead><tbody>{body}</tbody></table>")


AMPL_KW = ["subject to", "minimize", "maximize", "param", "check", "set", "var", "in", "sum",
           "setof", "reset"]
PY_KW = ["from", "import", "def", "return", "class", "for", "in", "if", "else", "elif", "with",
         "as", "assert", "and", "or", "not", "self", "None", "True", "False", "raise", "try",
         "except"]


def code_block(spec: str) -> str:
    """Inline a real source file (or a line range), escaped and lightly coloured.

    Guarantees the code shown on the page is the code committed to the repo.
    Spec: 'model/dcopf.mod' or 'model/acopf.mod:20-40'.
    """
    path, _, rng = spec.partition(":")
    lines = (ROOT / path).read_text().splitlines()
    if rng:
        a, b = rng.split("-")
        lines = lines[int(a) - 1:int(b)]
    kws = AMPL_KW if path.endswith(".mod") else PY_KW
    kw_re = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(kws, key=len, reverse=True)) + r")\b")
    out = []
    for ln in lines:
        # split off a trailing comment
        esc = (ln.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        cchar = "#"
        if cchar in esc:
            i = esc.index(cchar)
            head, tail = esc[:i], esc[i:]
        else:
            head, tail = esc, ""
        head = kw_re.sub(r'<span class="k">\1</span>', head)
        head = re.sub(r"\b(\d+\.?\d*)\b", r'<span class="num">\1</span>', head)
        comment = f'<span class="cm">{tail}</span>' if tail else ""
        out.append(head + comment)
    name = path.split("/")[-1]
    return (f'<figure class="code"><figcaption>{name}</figcaption>'
            f'<pre><code>{chr(10).join(out)}</code></pre></figure>')


TABLES = {
    "inventory": t_inventory,
    "reproduction": t_reproduction,
    "feasibility": t_feasibility,
    "solvetime": t_solvetime,
    "violations": t_violations,
    "dispatch14": t_dispatch14,
    "solverconfig": t_solverconfig,
    "methodtransfer": t_methodtransfer,
}


# --------------------------------------------------------------- values -----
def values():
    repro = load("reproduction.json")
    viol = load("violations.json")
    sens = load("sensitivity.json")
    feas = load("feasibility.json")
    v = {
        "ac14": num(repro["case14"]["ac_obj"]),
        "ac118": num(repro["case118"]["ac_obj"]),
        "ac14_err": sci(repro["case14"]["ac_relerr"]),
        "ac118_err": sci(repro["case118"]["ac_relerr"]),
        "gap14": num(repro["case14"]["soc_gap_pct"]),
        "gap30": num(repro["case30"]["soc_gap_pct"]),
        "gap118": num(repro["case118"]["soc_gap_pct"]),
        "worst_load_118": num(viol["case118"]["worst_loading_pct"], 0),
        "n_over_118": viol["case118"]["n_branch_over"],
        "n_vout_57": viol["case57"]["n_bus_v_out"],
        "worst_load_14": num(viol["case14"]["worst_loading_pct"], 0),
        "sens_from": sens["f_bus"],
        "sens_to": sens["t_bus"],
        "sens_derate": num(sens["derate_pct"], 0),
        "sens_cost_before": num(sens["cost_before"], 0),
        "sens_cost_after": num(sens["cost_after"], 0),
        "sens_lmp_from": num(sens["lmp_from_after"], 1),
        "sens_lmp_to": num(sens["lmp_to_after"], 1),
        "max_resid": sci(max(max(f["max_p_mismatch"], f["max_q_mismatch"]) for f in feas.values())),
        "n_cases": len(repro),
    }
    return v


# --------------------------------------------------------------- assemble ---
def build():
    template = (PAGE / "template.html").read_text()
    figs = {p.stem: p.read_text() for p in FIGURES.glob("*.svg")}
    vals = values()

    def repl(m):
        kind, key = m.group(1), m.group(2)
        if kind == "FIG":
            svg = figs.get(key, "")
            return f'<div class="fig">{svg}</div>' if svg else f"<!-- missing figure {key} -->"
        if kind == "TABLE":
            return f'<div class="tablewrap">{TABLES[key]()}</div>'
        if kind == "v":
            return str(vals[key])
        return m.group(0)

    html = re.sub(r"\{\{CODE:([^}]+)\}\}", lambda m: code_block(m.group(1)), template)
    html = re.sub(r"\{\{(FIG|TABLE|v):([a-zA-Z0-9_]+)\}\}", repl, html)

    # template.html is a <style>…</style> block followed by the body markup:
    # everything after </style> is the body. index.html wraps both in a document;
    # artifact.html keeps them body-only (the Artifact skeleton adds head/body).
    PAGE.mkdir(exist_ok=True)
    style_end = html.find("</style>")
    style_block = html[: style_end + len("</style>")]
    body_block = html[style_end + len("</style>"):]
    index = (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>BIS × AMPL — Optimal Power Flow</title>\n"
        "<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">\n"
        "<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>\n"
        "<link href=\"https://fonts.googleapis.com/css2?family=Geist:wght@400..800&family=Geist+Mono:wght@400..700&display=swap\" rel=\"stylesheet\">\n"
        f"{style_block}\n</head>\n<body>\n{body_block}\n</body>\n</html>\n"
    )
    (PAGE / "index.html").write_text(index)
    # artifact.html: title + style + body (the Artifact skeleton adds head/body).
    # A short gallery name (no dash-explainer); the descriptive subtitle rides the
    # Artifact `description` field at publish time.
    (PAGE / "artifact.html").write_text("<title>BIS × AMPL OPF</title>\n" + html)
    print(f"wrote page/index.html ({len(index):,} bytes) and page/artifact.html")


if __name__ == "__main__":
    build()
