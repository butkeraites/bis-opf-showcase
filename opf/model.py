"""amplpy driver: turn a :class:`~opf.matpower.Case` into a solved :class:`Result`.

Modern amplpy idiom throughout: bundled solver modules, model files read from
disk, data pushed as pandas DataFrames, ``solve_result`` checked as a
first-class status, and duals pulled back as DataFrames for LMPs. No AMPL IDE,
no ``.run`` scripts.

    OPF(case).solve(kind="ac", solver="ipopt", start="warm") -> Result
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from amplpy import AMPL

from .matpower import Case
from .result import Result

MODEL_DIR = Path(__file__).resolve().parent.parent / "model"

# balance-constraint name per model, used to extract nodal prices (LMPs)
_BALANCE = {"dc": "balance", "ac": "p_balance", "socp": "p_balance"}


class OPF:
    def __init__(self, case: Case):
        self.case = case

    # -- data loading ---------------------------------------------------------
    def _load(self, ampl: AMPL, *model_files: str) -> None:
        ampl.eval("reset;")
        ampl.read(str(MODEL_DIR / "common.mod"))
        for mf in model_files:
            ampl.read(str(MODEL_DIR / mf))
        ampl.get_parameter("baseMVA").set(self.case.base_mva)
        ampl.get_parameter("ref_bus").set(self.case.ref_bus)
        ampl.set_data(self.case.bus, "BUS")
        ampl.set_data(self.case.gen, "GEN")
        ampl.set_data(self.case.branch, "BRANCH")

    # -- starting points ------------------------------------------------------
    def _set(self, ampl: AMPL, name: str, values: dict) -> None:
        if name in _var_names(ampl):
            ampl.get_variable(name).set_values(values)

    def _flat_start(self, ampl: AMPL) -> None:
        c = self.case
        self._set(ampl, "theta", {i: 0.0 for i in c.bus.index})
        self._set(ampl, "p", {k: 0.5 * (r.Pmin + r.Pmax) for k, r in c.gen.iterrows()})
        self._set(ampl, "q", {k: 0.0 for k in c.gen.index})
        self._set(ampl, "V", {i: 1.0 for i in c.bus.index})
        self._set(ampl, "w", {i: 1.0 for i in c.bus.index})  # SOC lift: |V|^2
        self._set(ampl, "c", {l: 1.0 for l in c.branch.index})
        self._set(ampl, "s", {l: 0.0 for l in c.branch.index})

    def _apply_start(self, ampl: AMPL, dispatch: pd.DataFrame, volt: pd.DataFrame) -> None:
        self._set(ampl, "p", dispatch["p"].to_dict())
        self._set(ampl, "theta", volt["theta"].to_dict())
        self._set(ampl, "V", volt["V"].to_dict())
        if "q" in dispatch.columns:
            self._set(ampl, "q", dispatch["q"].to_dict())

    def _random_start(self, ampl: AMPL, rng: np.random.Generator) -> None:
        c = self.case
        self._set(ampl, "theta", {i: 0.0 for i in c.bus.index})
        self._set(ampl, "p", {k: rng.uniform(r.Pmin, r.Pmax) for k, r in c.gen.iterrows()})
        self._set(ampl, "V", {i: rng.uniform(r.Vmin, r.Vmax) for i, r in c.bus.iterrows()})
        self._set(ampl, "q", {k: 0.5 * (r.Qmin + r.Qmax) for k, r in c.gen.iterrows()})

    # -- solve ----------------------------------------------------------------
    def solve(
        self,
        kind: str = "ac",
        solver: str | None = None,
        start: str = "flat",
        multistart: int = 0,
    ) -> Result:
        solver = solver or ("highs" if kind == "dc" else "ipopt")
        model_files = {
            "dc": ["dcopf.mod"],
            "ac": ["acopf.mod"],
            "socp": ["socp.mod"],
        }[kind]

        # A small multistart for the nonconvex AC problem: keep the best objective.
        if kind == "ac" and multistart > 0:
            best: Result | None = None
            rng = np.random.default_rng(20260709)
            starts = ["flat", "warm"] + [f"rand{i}" for i in range(multistart)]
            for s in starts:
                r = self._solve_once(kind, solver, s, model_files, rng)
                if r.solved and (best is None or r.objective < best.objective - 1e-9):
                    best = r
            if best is not None:
                best.start = "multistart"
                return best
            # fall through to a single reported attempt if nothing solved
            return self._solve_once(kind, solver, "flat", model_files, rng)

        return self._solve_once(kind, solver, start, model_files, np.random.default_rng(1))

    def _solve_once(self, kind, solver, start, model_files, rng) -> Result:
        ampl = AMPL()
        try:
            self._load(ampl, *model_files)

            # starting point
            if start == "warm" and kind == "ac":
                dc = self.solve(kind="dc", solver="highs")
                self._apply_start(ampl, dc.dispatch, dc.voltages)
            elif start.startswith("rand"):
                self._random_start(ampl, rng)
            else:
                self._flat_start(ampl)

            ampl.set_option("solver", solver)
            if solver == "ipopt":
                # print_level 5 gives the iteration/Jacobian stats we parse; the
                # log is captured into a string (get_output), not printed.
                ampl.set_option(
                    "ipopt_options",
                    "print_level=5 tol=1e-9 constr_viol_tol=1e-9 max_iter=3000",
                )
            elif solver == "highs":
                ampl.set_option("highs_options", "outlev=0")

            t0 = time.perf_counter()
            log = ampl.get_output("solve;")
            wall = time.perf_counter() - t0

            sr = ampl.get_value("solve_result")
            obj = _safe(ampl, "cost")
            n_vars = int(ampl.get_value("_nvars"))
            n_cons = int(ampl.get_value("_ncons"))

            res = Result(
                case=self.case.name,
                kind=kind,
                solver=solver,
                start=start,
                solve_result=sr,
                objective=float(obj),
                wall_time=wall,
                n_vars=n_vars,
                n_cons=n_cons,
                message=_last_solve_message(ampl).strip(),
            )
            res.iterations, res.jac_nonzeros = _parse_ipopt(log)
            if res.solved:
                self._collect(ampl, kind, res)
            return res
        finally:
            ampl.close()

    def _collect(self, ampl: AMPL, kind: str, res: Result) -> None:
        c = self.case
        base = c.base_mva

        # dispatch
        p = ampl.get_variable("p").get_values().to_pandas()
        p.columns = ["p"]
        disp = c.gen[["gen_bus", "Pmin", "Pmax"]].copy()
        disp["p"] = p["p"]
        if "q" in _var_names(ampl):
            q = ampl.get_variable("q").get_values().to_pandas()
            q.columns = ["q"]
            disp["q"] = q["q"]
            disp["Qmin"] = c.gen["Qmin"]
            disp["Qmax"] = c.gen["Qmax"]
        res.dispatch = disp

        # voltages: magnitude from V (AC/PF), sqrt(w) (SOC lift), or flat (DC)
        names = _var_names(ampl)
        volt = pd.DataFrame(index=c.bus.index)
        volt.index.name = "bus"
        if "V" in names:
            V = ampl.get_variable("V").get_values().to_pandas()
            volt["V"] = V[V.columns[-1]]
        elif "w" in names:
            w = ampl.get_variable("w").get_values().to_pandas()
            volt["V"] = np.sqrt(w[w.columns[-1]])
        else:
            volt["V"] = 1.0  # DC assumes flat voltage
        if "theta" in names:
            th = ampl.get_variable("theta").get_values().to_pandas()
            volt["theta"] = th[th.columns[-1]]
        else:
            volt["theta"] = float("nan")  # SOC has no explicit angles
        res.voltages = volt

        # flows + loading
        res.flows = self._flows(ampl, kind)

        # LMPs from the active-power balance dual, converted to $/MWh
        try:
            duals = ampl.get_constraint(_BALANCE[kind]).get_values().to_pandas()
            duals.columns = ["dual"]
            lmp = pd.DataFrame(index=c.bus.index)
            lmp.index.name = "bus"
            lmp["lmp"] = duals["dual"] / base
            res.lmps = lmp
        except Exception as e:  # duals unavailable — surface it, don't hide it
            import sys

            print(f"[warn] LMP extraction failed for {self.case.name}/{kind}: {e}", file=sys.stderr)
            res.lmps = pd.DataFrame()

    def _flows(self, ampl: AMPL, kind: str) -> pd.DataFrame:
        c = self.case
        fl = pd.DataFrame(index=c.branch.index)
        fl.index.name = "branch"
        fl["f_bus"] = c.branch["f_bus"]
        fl["t_bus"] = c.branch["t_bus"]
        fl["rate_a"] = c.branch["rate_a"]
        names = _var_names(ampl)
        if kind == "dc":
            f = ampl.get_variable("f").get_values().to_pandas()
            f.columns = ["f"]
            fl["Pf"] = f["f"]
            fl["Pt"] = -f["f"]
            fl["Qf"] = 0.0
            fl["Qt"] = 0.0
            fl["loading"] = fl["Pf"].abs() / fl["rate_a"]
        elif {"Pf", "Qf", "Pt", "Qt"} <= names:
            for col in ("Pf", "Qf", "Pt", "Qt"):
                v = ampl.get_variable(col).get_values().to_pandas()
                v.columns = [col]
                fl[col] = v[col]
            s_from = np.hypot(fl["Pf"], fl["Qf"])
            s_to = np.hypot(fl["Pt"], fl["Qt"])
            fl["loading"] = np.maximum(s_from, s_to) / fl["rate_a"]
        return fl


# ---- helpers ----------------------------------------------------------------
def _var_names(ampl: AMPL) -> set[str]:
    return {name for name, _ in ampl.get_variables()}


def _safe(ampl: AMPL, obj: str) -> float:
    try:
        return ampl.get_value(obj)
    except Exception:
        return float("nan")


def _last_solve_message(ampl: AMPL) -> str:
    try:
        return ampl.get_value("solve_message")
    except Exception:
        return ""


def _parse_ipopt(log: str) -> tuple[int, int]:
    """Pull iteration count and constraint-Jacobian nonzeros from IPOPT output."""
    iters, nz = -1, -1
    m = re.search(r"Number of Iterations\.*:\s*(\d+)", log)
    if m:
        iters = int(m.group(1))
    m = re.search(r"Number of nonzeros in (?:constraint|equality constraint) Jacobian\.*:\s*(\d+)", log)
    if m:
        nz = int(m.group(1))
    if iters < 0:  # HiGHS (DC) reports simplex/barrier iterations
        s = re.search(r"(\d+)\s+simplex iterations", log)
        bnz = re.search(r"(\d+)\s+barrier iterations", log)
        if s or bnz:
            iters = (int(s.group(1)) if s else 0) + (int(bnz.group(1)) if bnz else 0)
    return iters, nz
