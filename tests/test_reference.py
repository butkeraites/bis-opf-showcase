"""Acceptance tests: the committed results must meet the bar from the plan (§1).

These read results/ (regenerate with ``make results``) so CI checks the exact
numbers the page renders. A fast end-to-end solve of case14 guards the pipeline
itself without needing a large-case license.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from opf.matpower import load_case
from opf.model import OPF
from opf.powerflow import residual

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
DATA = ROOT / "data" / "pglib"

pytestmark = pytest.mark.skipif(
    not (RESULTS / "reproduction.json").exists(),
    reason="run `make results` first to generate committed results",
)


def _load(name):
    return json.loads((RESULTS / name).read_text())


def test_ac_reproduces_pglib_baseline():
    """AC objective within 1e-5 relative of the PGLib baseline (the advertised bar)."""
    repro = _load("reproduction.json")
    assert repro, "no cases solved"
    for case, r in repro.items():
        assert r["ac_relerr"] <= 1e-5, f"{case}: AC relerr {r['ac_relerr']:.2e}"


def test_dc_reproduces_pglib_baseline():
    """DC objective within 5e-5 relative of the PGLib PowerModels DC baseline."""
    for case, r in _load("reproduction.json").items():
        assert r["dc_relerr"] <= 5e-5, f"{case}: DC relerr {r['dc_relerr']:.2e}"


def test_soc_is_a_valid_lower_bound():
    """SOC objective <= AC objective, and the gap reproduces PGLib's within 0.2 pt."""
    for case, r in _load("reproduction.json").items():
        assert r["soc_obj"] <= r["ac_obj"] + 1e-3, f"{case}: SOC above AC"
        assert abs(r["soc_gap_pct"] - r["soc_gap_base"]) <= 0.2, f"{case}: SOC gap off"


def test_ac_solution_is_physically_feasible():
    """Independent power-flow residual at the AC solution is tiny (<= 1e-5 p.u.)."""
    for case, f in _load("feasibility.json").items():
        assert f["max_p_mismatch"] <= 1e-5, f"{case}: P mismatch {f['max_p_mismatch']:.2e}"
        assert f["max_q_mismatch"] <= 1e-5, f"{case}: Q mismatch {f['max_q_mismatch']:.2e}"


def test_summary_covers_all_solved_cases():
    repro = _load("reproduction.json")
    cfg = _load("solver_config.json")
    assert set(repro) == set(cfg["cases_solved"])


@pytest.mark.needs_ipopt
def test_case14_end_to_end_solve():
    """Fast, license-free: a fresh case14 solve reproduces the baseline + physics."""
    case = load_case(DATA / "pglib_opf_case14_ieee.m")
    opf = OPF(case)
    ac = opf.solve(kind="ac", start="flat")
    assert ac.solved
    assert abs(ac.objective - 2178.1) / 2178.1 <= 1e-4
    pg = {k: ac.dispatch.loc[k, "p"] for k in case.gen.index}
    qg = {k: ac.dispatch.loc[k, "q"] for k in case.gen.index}
    res = residual(case, ac.voltages["V"], ac.voltages["theta"], pg, qg)
    assert res["max_p_mismatch"] <= 1e-5
    assert res["max_q_mismatch"] <= 1e-5
