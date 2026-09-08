"""Loader unit tests: counts, per-unit conversion, and the data checks."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from opf.matpower import CaseError, load_case

DATA = Path(__file__).resolve().parent.parent / "data" / "pglib"

EXPECTED = {  # (buses, branches, gens) from the PGLib IEEE cases
    "case14": (14, 20, 5),
    "case30": (30, 41, 6),
    "case57": (57, 80, 7),
    "case118": (118, 186, 54),
}


@pytest.mark.parametrize("name,dims", EXPECTED.items())
def test_dimensions(name, dims):
    c = load_case(DATA / f"pglib_opf_{name}_ieee.m")
    assert (c.n_bus, c.n_branch, c.n_gen) == dims


def test_case14_perunit_and_cost():
    c = load_case(DATA / "pglib_opf_case14_ieee.m")
    assert c.base_mva == 100.0
    assert c.ref_bus == 1
    # bus 3 demand 94.2 MW -> 0.942 p.u.
    assert c.bus.loc[3, "Pd"] == pytest.approx(0.942, abs=1e-9)
    # gen 1 Pmax 340 MW -> 3.40 p.u.; cost c1 = 7.920951 $/MWh -> *baseMVA
    assert c.gen.loc[1, "Pmax"] == pytest.approx(3.40, abs=1e-9)
    assert c.gen.loc[1, "c1"] == pytest.approx(7.920951 * 100.0, rel=1e-9)
    assert c.gen.loc[1, "c2"] == 0.0  # these cases carry linear cost


def test_branch_conventions():
    c = load_case(DATA / "pglib_opf_case14_ieee.m")
    # branch 8 is transformer 4-7 with tap 0.978, r = 0
    br = c.branch.loc[8]
    assert (int(br.f_bus), int(br.t_bus)) == (4, 7)
    assert br.tap == pytest.approx(0.978)
    # a plain line keeps tap = 1.0 and angle limits map deg -> rad (+/-30)
    line = c.branch.loc[1]
    assert line.tap == 1.0
    assert line.angmax == pytest.approx(math.radians(30.0))


def test_checks_reject_bad_data(tmp_path):
    bad = tmp_path / "bad.m"
    bad.write_text(
        "mpc.baseMVA = 100.0;\n"
        "mpc.bus = [ 1 1 0 0 0 0 1 1 0 1 1 1.06 0.94; ];\n"  # no reference bus (type 3)
        "mpc.gen = [ 1 0 0 0 0 1 100 1 10 0; ];\n"
        "mpc.gencost = [ 2 0 0 3 0 1 0; ];\n"
        "mpc.branch = [ ];\n"
    )
    with pytest.raises(CaseError):
        load_case(bad)
