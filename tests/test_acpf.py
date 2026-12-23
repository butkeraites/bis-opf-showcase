"""Cross-check: the AMPL power-flow model (acpf.mod) and the independent NumPy
Newton solver (opf.powerflow) must agree on the same fixed schedule. Two
implementations from different toolchains landing on the same voltages is the
strongest evidence the pi-model is coded correctly."""
from __future__ import annotations

from pathlib import Path

import pytest
from amplpy import AMPL

from opf.matpower import load_case
from opf.model import OPF
from opf.powerflow import ac_power_flow

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "model"
DATA = ROOT / "data" / "pglib"


def _ampl_acpf(case, p_set, vset):
    a = AMPL()
    a.eval("reset;")
    a.read(str(MODEL / "common.mod"))
    a.read(str(MODEL / "acpf.mod"))
    a.get_parameter("baseMVA").set(case.base_mva)
    a.get_parameter("ref_bus").set(case.ref_bus)
    a.set_data(case.bus, "BUS")
    a.set_data(case.gen, "GEN")
    a.set_data(case.branch, "BRANCH")
    a.get_parameter("p_set").set_values(p_set)
    a.get_parameter("vset").set_values(vset)
    a.get_variable("V").set_values({i: 1.0 for i in case.bus.index})
    a.get_variable("theta").set_values({i: 0.0 for i in case.bus.index})
    a.set_option("solver", "ipopt")
    a.set_option("ipopt_options", "print_level=0 tol=1e-9")
    a.get_output("solve;")
    assert a.get_value("solve_result") == "solved"
    V = a.get_variable("V").get_values().to_pandas()
    a.close()
    return V[V.columns[-1]]


@pytest.mark.needs_ipopt
def test_acpf_matches_newton_on_case14():
    case = load_case(DATA / "pglib_opf_case14_ieee.m")
    ac = OPF(case).solve(kind="ac", start="flat")

    # a self-consistent schedule: the AC-OPF active dispatch and gen-bus voltages
    p_set = {k: ac.dispatch.loc[k, "p"] for k in case.gen.index}
    gen_buses = [int(b) for b in case.gen["gen_bus"].unique()]
    vset = {int(b): float(ac.voltages.loc[int(b), "V"]) for b in case.bus.index}

    # NumPy Newton power flow with the same fixed schedule
    pf = ac_power_flow(case, p_set, {b: vset[b] for b in gen_buses})
    assert pf.converged

    # AMPL acpf.mod with the same fixed schedule
    v_ampl = _ampl_acpf(case, p_set, vset)

    diff = (pf.vmag - v_ampl.reindex(pf.vmag.index)).abs().max()
    assert diff < 1e-4, f"AMPL vs Newton voltage disagreement: {diff:.2e}"
