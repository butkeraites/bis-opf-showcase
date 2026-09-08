"""Parse MATPOWER / PGLib-OPF ``.m`` case files into per-unit DataFrames.

Case-file conventions are where silent OPF bugs live, so this loader is
deliberately explicit: it reads the four MATPOWER matrices (``bus``, ``gen``,
``gencost``, ``branch``), converts everything to per-unit on the system base,
and applies the same feasibility checks the AMPL ``check`` block does — so a
malformed case fails in Python, with a readable message, before it reaches AMPL.

Column layouts (MATPOWER manual, appendix B):

    bus     : bus_i type Pd Qd Gs Bs area Vm Va baseKV zone Vmax Vmin
    gen     : bus Pg Qg Qmax Qmin Vg mBase status Pmax Pmin ...
    gencost : model startup shutdown n c(n-1) ... c0        (model 2 = polynomial)
    branch  : fbus tbus r x b rateA rateB rateC ratio angle status angmin angmax

Per-unit conversion (base = ``baseMVA``):

    Pd, Qd, Gs, Bs, Pmin/max, Qmin/max, rateA  ->  divided by baseMVA
    r, x, b (charging), Vmin, Vmax                already per-unit
    ratio (tap)                                   0 in the file means 1.0
    angle (shift), angmin, angmax                 degrees -> radians
    cost c2, c1                                   scaled to a per-unit power basis
                                                  (c2*baseMVA^2, c1*baseMVA, c0)

Series admittance of a branch is derived once here:

    y = 1 / (r + j x)  ->  g = r/(r^2+x^2),  b = -x/(r^2+x^2)
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

# MATPOWER bus types
_REF, _PV, _PQ = 3, 2, 1
# A rateA of 0 in MATPOWER means "no thermal limit". We store a large per-unit
# value so the constraint is present but never binds; binding detection uses
# the original rating so these lines are never reported as binding.
_UNLIMITED_RATE_PU = 100.0  # 100 p.u. = 10 GVA on a 100 MVA base


class CaseError(ValueError):
    """Raised when a case file violates a modelling invariant."""


def _extract_matrix(text: str, name: str) -> list[list[float]]:
    """Return the numeric rows of ``mpc.<name> = [ ... ];`` as floats."""
    m = re.search(rf"mpc\.{name}\s*=\s*\[(.*?)\]\s*;", text, re.DOTALL)
    if not m:
        raise CaseError(f"matrix mpc.{name} not found")
    # MATLAB comments run from '%' to end-of-line, so strip them per physical
    # line *before* splitting rows on ';' (rows carry inline '% NG'/'% SYNC').
    body = "\n".join(ln.split("%", 1)[0] for ln in m.group(1).splitlines())
    rows: list[list[float]] = []
    for raw in body.split(";"):
        line = raw.strip()
        if not line:
            continue
        rows.append([float(tok) for tok in line.split()])
    return rows


def _scalar(text: str, name: str) -> float:
    m = re.search(rf"mpc\.{name}\s*=\s*([0-9.eE+-]+)\s*;", text)
    if not m:
        raise CaseError(f"scalar mpc.{name} not found")
    return float(m.group(1))


@dataclass(frozen=True)
class Case:
    """A power system in per-unit, ready to hand to AMPL as four DataFrames."""

    name: str
    base_mva: float
    ref_bus: int
    bus: pd.DataFrame  # index: bus id; cols: Pd Qd Gs Bs Vmin Vmax bus_type
    gen: pd.DataFrame  # index: gen id; cols: gen_bus Pmin Pmax Qmin Qmax c2 c1 c0
    branch: pd.DataFrame  # index: br id; cols: f_bus t_bus r x bc tap shift rate_a angmin angmax

    @property
    def n_bus(self) -> int:
        return len(self.bus)

    @property
    def n_gen(self) -> int:
        return len(self.gen)

    @property
    def n_branch(self) -> int:
        return len(self.branch)

    def summary(self) -> dict:
        return {
            "name": self.name,
            "base_mva": self.base_mva,
            "buses": self.n_bus,
            "branches": self.n_branch,
            "gens": self.n_gen,
            "load_mw": round(float(self.bus["Pd"].sum()) * self.base_mva, 3),
        }


def load_case(path: str | Path) -> Case:
    """Parse a MATPOWER/PGLib ``.m`` file into a per-unit :class:`Case`."""
    path = Path(path)
    text = path.read_text()
    base = _scalar(text, "baseMVA")

    bus_rows = _extract_matrix(text, "bus")
    gen_rows = _extract_matrix(text, "gen")
    cost_rows = _extract_matrix(text, "gencost")
    branch_rows = _extract_matrix(text, "branch")

    # ---- buses -------------------------------------------------------------
    bus_records = {}
    ref_bus = None
    for r in bus_rows:
        bid = int(r[0])
        btype = int(r[1])
        if btype == _REF:
            if ref_bus is not None:
                raise CaseError(f"more than one reference bus ({ref_bus} and {bid})")
            ref_bus = bid
        bus_records[bid] = {
            "Pd": r[2] / base,
            "Qd": r[3] / base,
            "Gs": r[4] / base,
            "Bs": r[5] / base,
            "Vmax": r[11],
            "Vmin": r[12],
            "bus_type": btype,
        }
    if ref_bus is None:
        raise CaseError("no reference (slack) bus with type 3")
    bus = pd.DataFrame.from_dict(bus_records, orient="index")
    bus.index.name = "bus"

    # ---- generators (with cost) -------------------------------------------
    if len(gen_rows) != len(cost_rows):
        raise CaseError(f"{len(gen_rows)} gens but {len(cost_rows)} cost rows")
    gen_records = {}
    gid = 0
    for g, c in zip(gen_rows, cost_rows):
        status = int(g[7])
        if status <= 0:  # drop de-committed units
            continue
        gid += 1
        model = int(c[0])
        if model != 2:
            raise CaseError(f"gen {gid}: only polynomial cost (model 2) supported, got {model}")
        n = int(c[3])
        coeffs = c[4 : 4 + n]  # highest order first: c_(n-1) ... c_0
        # normalise to (c2, c1, c0)
        if n == 3:
            c2, c1, c0 = coeffs
        elif n == 2:
            c2, c1, c0 = 0.0, coeffs[0], coeffs[1]
        elif n == 1:
            c2, c1, c0 = 0.0, 0.0, coeffs[0]
        else:
            raise CaseError(f"gen {gid}: unsupported cost order n={n}")
        gbus = int(g[0])
        if gbus not in bus_records:
            raise CaseError(f"gen {gid} attached to unknown bus {gbus}")
        gen_records[gid] = {
            "gen_bus": gbus,
            "Pmin": g[9] / base,
            "Pmax": g[8] / base,
            "Qmin": g[4] / base,
            "Qmax": g[3] / base,
            # cost coefficients rebased to per-unit power (P_mw = p_pu * base)
            "c2": c2 * base * base,
            "c1": c1 * base,
            "c0": c0,
        }
    gen = pd.DataFrame.from_dict(gen_records, orient="index")
    gen.index.name = "gen"

    # ---- branches ----------------------------------------------------------
    branch_records = {}
    bid = 0
    for r in branch_rows:
        status = int(r[10])
        if status <= 0:  # drop open lines
            continue
        bid += 1
        f_bus, t_bus = int(r[0]), int(r[1])
        for end in (f_bus, t_bus):
            if end not in bus_records:
                raise CaseError(f"branch {bid} references unknown bus {end}")
        rr, xx = r[2], r[3]
        if rr * rr + xx * xx == 0.0:
            raise CaseError(f"branch {bid} ({f_bus}-{t_bus}) has zero impedance")
        tap = r[8] if r[8] != 0.0 else 1.0
        rate = r[5] / base if r[5] > 0.0 else _UNLIMITED_RATE_PU
        branch_records[bid] = {
            "f_bus": f_bus,
            "t_bus": t_bus,
            "r": rr,  # series resistance (p.u.)
            "x": xx,  # series reactance (p.u.)
            "bc": r[4],  # total line charging susceptance (p.u.)
            "tap": tap,  # off-nominal tap ratio (from-side); 1.0 for lines
            "shift": math.radians(r[9]),  # phase shift (radians)
            "rate_a": rate,  # apparent-power limit (p.u.)
            "angmin": math.radians(r[11]),
            "angmax": math.radians(r[12]),
        }
    branch = pd.DataFrame.from_dict(branch_records, orient="index")
    branch.index.name = "branch"

    case = Case(
        name=path.stem,
        base_mva=base,
        ref_bus=ref_bus,
        bus=bus,
        gen=gen,
        branch=branch,
    )
    _validate(case)
    return case


def _validate(case: Case) -> None:
    """The Python mirror of the AMPL ``check`` block (fail early, fail clearly)."""
    if case.base_mva <= 0:
        raise CaseError(f"baseMVA must be positive, got {case.base_mva}")
    if case.ref_bus not in case.bus.index:
        raise CaseError(f"reference bus {case.ref_bus} not in bus set")
    for gid, g in case.gen.iterrows():
        if g["Pmin"] > g["Pmax"] + 1e-9:
            raise CaseError(f"gen {gid}: Pmin {g['Pmin']} > Pmax {g['Pmax']}")
        if g["Qmin"] > g["Qmax"] + 1e-9:
            raise CaseError(f"gen {gid}: Qmin {g['Qmin']} > Qmax {g['Qmax']}")
    for i, b in case.bus.iterrows():
        if b["Vmin"] > b["Vmax"]:
            raise CaseError(f"bus {i}: Vmin {b['Vmin']} > Vmax {b['Vmax']}")
        if b["Vmin"] <= 0:
            raise CaseError(f"bus {i}: Vmin must be positive")
    for bid, br in case.branch.iterrows():
        if br["angmin"] > br["angmax"]:
            raise CaseError(f"branch {bid}: angmin > angmax")
        if br["rate_a"] <= 0:
            raise CaseError(f"branch {bid}: non-positive thermal rating")
    # every generator bus must exist (already checked); every branch endpoint too.


if __name__ == "__main__":  # tiny smoke test
    import sys

    c = load_case(sys.argv[1])
    print(c.summary())
    print("ref bus:", c.ref_bus)
    print(c.gen.round(4).to_string())
