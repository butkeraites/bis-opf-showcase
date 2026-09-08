"""Solve every case × model, verify, and write results/ — the single source of
every number the page and figures render. Cases that exceed the active AMPL
license size cap are skipped with a logged note, so this runs on the free demo
(case14, case30) and, once a Community Edition license is activated, on all four.

    python scripts/run_all.py
"""
from __future__ import annotations

import csv
import dataclasses
import json
import platform
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from opf.matpower import load_case  # noqa: E402
from opf.model import OPF  # noqa: E402
from opf.powerflow import ac_power_flow, residual  # noqa: E402

RESULTS = ROOT / "results"
DATA = ROOT / "data" / "pglib"

CASES = ["case14", "case30", "case57", "case118"]

# PGLib-OPF published baseline (PowerModels.jl + IPOPT), from data/BASELINE.md,
# "Typical Operating Conditions". The external reference we reproduce against.
BASELINE = {
    "case14": {"dc": 2051.5, "ac": 2178.1, "soc_gap": 0.11},
    "case30": {"dc": 7472.8, "ac": 8208.5, "soc_gap": 18.84},
    "case57": {"dc": 34773.0, "ac": 37589.0, "soc_gap": 0.16},
    "case118": {"dc": 93101.0, "ac": 97214.0, "soc_gap": 0.91},
}

BIND_TOL = 1e-4  # fraction / p.u. tolerance for calling a constraint "binding"


def _pglib(case: str) -> Path:
    return DATA / f"pglib_opf_{case}_ieee.m"


def binding_counts(case, ac) -> dict:
    """Count binding thermal / voltage / angle constraints at the AC solution."""
    thermal = int((ac.flows["loading"] >= 1.0 - BIND_TOL).sum())
    v = ac.voltages["V"]
    at_vmin = int((v <= case.bus["Vmin"] + BIND_TOL).sum())
    at_vmax = int((v >= case.bus["Vmax"] - BIND_TOL).sum())
    ang = 0
    th = ac.voltages["theta"]
    for bid, br in case.branch.iterrows():
        d = th[int(br.f_bus)] - th[int(br.t_bus)]
        if d <= br.angmin + BIND_TOL or d >= br.angmax - BIND_TOL:
            ang += 1
    return {"thermal": thermal, "v_lower": at_vmin, "v_upper": at_vmax, "angle": ang}


def what_dc_misses(case, dc) -> dict:
    """Hand the DC dispatch to the true AC physics; report the violations."""
    pg = {k: dc.dispatch.loc[k, "p"] for k in case.gen.index}
    vg = {int(b): 1.0 for b in case.gen["gen_bus"].unique()}  # DC assumes |V|=1
    pf = ac_power_flow(case, pg, vg)
    vmin, vmax = case.bus["Vmin"], case.bus["Vmax"]
    v_out = pf.vmag[(pf.vmag < vmin - 1e-6) | (pf.vmag > vmax + 1e-6)]
    over = pf.flows[pf.flows["loading"] > 1.0 + 1e-6]
    return {
        "converged": bool(pf.converged),
        "n_branch_over": int(len(over)),
        "worst_loading_pct": round(float(pf.flows["loading"].max() * 100), 2),
        "worst_branch": int(pf.flows["loading"].idxmax()),
        "n_bus_v_out": int(len(v_out)),
        "worst_v_low": round(float(pf.vmag.min()), 4),
        "worst_v_high": round(float(pf.vmag.max()), 4),
        "vmin": round(float(vmin.min()), 3),
        "vmax": round(float(vmax.max()), 3),
        "per_branch": [
            {"branch": int(b), "f_bus": int(r.f_bus), "t_bus": int(r.t_bus),
             "loading_pct": round(float(r.loading * 100), 2)}
            for b, r in pf.flows.sort_values("loading", ascending=False).head(24).iterrows()
        ],
        "per_bus_v": [
            {"bus": int(b), "v": round(float(val), 4)} for b, val in pf.vmag.items()
        ],
    }


def sensitivity(case, ac) -> dict:
    """Derate the most-loaded case14 line to congest it; show LMP separation.

    Congestion needs the rating below the pre-derate flow; too far and the case
    goes infeasible. We take the most aggressive derate that still solves.
    """
    worst = ac.flows["loading"].idxmax()
    br = case.branch.loc[worst]
    base_flow = ac.flows.loc[worst, "loading"] * br.rate_a  # apparent power at solution
    f_bus, t_bus = int(br.f_bus), int(br.t_bus)
    ac2, derate = None, None
    for d in (0.70, 0.75, 0.80, 0.85, 0.90, 0.95):
        new_branch = case.branch.copy()
        new_branch.loc[worst, "rate_a"] = base_flow * d
        cand = OPF(dataclasses.replace(case, branch=new_branch)).solve(kind="ac", start="flat")
        if cand.solved and not cand.lmps.empty:
            ac2, derate = cand, d
            break
    if ac2 is None:  # could not congest feasibly; report the base only
        return {"line": int(worst), "f_bus": f_bus, "t_bus": t_bus, "congested": False}
    return {
        "line": int(worst),
        "f_bus": f_bus,
        "t_bus": t_bus,
        "congested": True,
        "derate_pct": round((1 - derate) * 100, 1),
        "rate_before": round(float(br.rate_a * case.base_mva), 2),
        "rate_after": round(float(base_flow * derate * case.base_mva), 2),
        "cost_before": round(float(ac.objective), 2),
        "cost_after": round(float(ac2.objective), 2),
        "lmp_from_before": round(float(ac.lmps.loc[f_bus, "lmp"]), 4),
        "lmp_to_before": round(float(ac.lmps.loc[t_bus, "lmp"]), 4),
        "lmp_from_after": round(float(ac2.lmps.loc[f_bus, "lmp"]), 4),
        "lmp_to_after": round(float(ac2.lmps.loc[t_bus, "lmp"]), 4),
        "solved_after": ac2.solve_result,
    }


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    summary_rows = []
    reproduction = {}
    feasibility = {}
    violations = {}
    sens = {}
    solved_cases = []

    for case_name in CASES:
        path = _pglib(case_name)
        if not path.exists():
            print(f"[skip] {case_name}: data file missing")
            continue
        case = load_case(path)
        opf = OPF(case)
        print(f"\n=== {case_name} ({case.n_bus} bus / {case.n_branch} branch / {case.n_gen} gen) ===")

        results = {}
        try:
            results["dc"] = opf.solve(kind="dc")
            results["ac"] = opf.solve(kind="ac", start="flat", multistart=3)
            results["socp"] = opf.solve(kind="socp", start="flat")
        except Exception as e:
            msg = str(e).strip().splitlines()[0][:90]
            print(f"[skip] {case_name}: {msg}")
            continue
        if not all(r.solved for r in results.values()):
            print(f"[skip] {case_name}: not all models solved "
                  f"({ {k: v.solve_result for k, v in results.items()} })")
            continue

        solved_cases.append(case_name)
        for kind, r in results.items():
            (RESULTS / f"{case_name}_{kind}.json").write_text(json.dumps(r.to_json(), indent=2))
            summary_rows.append({
                "case": case_name, "kind": kind, "solver": r.solver, "start": r.start,
                "objective": round(r.objective, 4), "solve_result": r.solve_result,
                "wall_time_s": round(r.wall_time, 4), "n_vars": r.n_vars, "n_cons": r.n_cons,
                "iterations": r.iterations, "jac_nonzeros": r.jac_nonzeros,
            })

        ac, dc, soc = results["ac"], results["dc"], results["socp"]
        gap = 100 * (ac.objective - soc.objective) / ac.objective
        base = BASELINE[case_name]
        reproduction[case_name] = {
            "buses": case.n_bus, "branches": case.n_branch, "gens": case.n_gen,
            "dc_obj": round(dc.objective, 2), "dc_base": base["dc"],
            "dc_relerr": abs(dc.objective - base["dc"]) / base["dc"],
            "ac_obj": round(ac.objective, 2), "ac_base": base["ac"],
            "ac_relerr": abs(ac.objective - base["ac"]) / base["ac"],
            "soc_obj": round(soc.objective, 2), "soc_gap_pct": round(gap, 2),
            "soc_gap_base": base["soc_gap"],
        }
        print(f"  DC {dc.objective:.2f} (base {base['dc']}, relerr "
              f"{reproduction[case_name]['dc_relerr']:.1e})")
        print(f"  AC {ac.objective:.2f} (base {base['ac']}, relerr "
              f"{reproduction[case_name]['ac_relerr']:.1e}, {ac.iterations} it, start={ac.start})")
        print(f"  SOC {soc.objective:.2f}  gap {gap:.2f}% (base {base['soc_gap']}%)")

        # feasibility: independent residual + binding counts
        pg = {k: ac.dispatch.loc[k, "p"] for k in case.gen.index}
        qg = {k: ac.dispatch.loc[k, "q"] for k in case.gen.index}
        res = residual(case, ac.voltages["V"], ac.voltages["theta"], pg, qg)
        feasibility[case_name] = {**res, "binding": binding_counts(case, ac)}
        print(f"  residual maxP={res['max_p_mismatch']:.1e} maxQ={res['max_q_mismatch']:.1e} "
              f"binding={feasibility[case_name]['binding']}")

        # what DC misses
        violations[case_name] = what_dc_misses(case, dc)
        v = violations[case_name]
        print(f"  DC->AC: {v['n_branch_over']} over rating (worst {v['worst_loading_pct']}%), "
              f"{v['n_bus_v_out']} buses out of V band")

        # sensitivity only on the fully-illustrated case14
        if case_name == "case14":
            sens = sensitivity(case, ac)
            if sens.get("congested"):
                print(f"  sensitivity: derate line {sens['line']} ({sens['f_bus']}-{sens['t_bus']}) "
                      f"by {sens['derate_pct']}% -> cost {sens['cost_before']}->{sens['cost_after']}, "
                      f"LMP {sens['lmp_from_after']} vs {sens['lmp_to_after']}")
            else:
                print(f"  sensitivity: line {sens['line']} could not be congested feasibly")

    # ---- write aggregate artifacts -----------------------------------------
    with (RESULTS / "summary.csv").open("w", newline="") as f:
        if summary_rows:
            w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
            w.writeheader()
            w.writerows(summary_rows)
    (RESULTS / "reproduction.json").write_text(json.dumps(reproduction, indent=2))
    (RESULTS / "feasibility.json").write_text(json.dumps(feasibility, indent=2))
    (RESULTS / "violations.json").write_text(json.dumps(violations, indent=2))
    (RESULTS / "sensitivity.json").write_text(json.dumps(sens, indent=2))
    (RESULTS / "solver_config.json").write_text(json.dumps(_solver_config(solved_cases), indent=2))
    print(f"\nWrote results for: {', '.join(solved_cases) or '(none)'}")


def _solver_config(solved_cases: list[str]) -> dict:
    from amplpy import modules

    return {
        "cases_solved": solved_cases,
        "solvers": {
            "dc": {"name": "HiGHS", "purpose": "convex QP/LP", "options": "outlev=0"},
            "ac": {"name": "IPOPT", "linear_solver": "MUMPS", "purpose": "nonconvex NLP",
                   "options": "print_level=5 tol=1e-9 constr_viol_tol=1e-9 max_iter=3000",
                   "start": "flat / warm-from-DC / multistart (best reported)"},
            "socp": {"name": "IPOPT", "purpose": "convex NLP (global by convexity)",
                     "options": "print_level=5 tol=1e-9 constr_viol_tol=1e-9 max_iter=3000"},
        },
        "modules": sorted(modules.installed()),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "note": "Open-source solvers only; every number is reproducible from a clean clone.",
    }


if __name__ == "__main__":
    main()
