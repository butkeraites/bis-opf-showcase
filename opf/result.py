"""Typed result of a single OPF solve."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Result:
    """Everything a downstream service (or a validation script) needs.

    Objective is in $/h; dispatch/flows are per-unit; ``lmps`` are $/MWh.
    ``solve_result`` is AMPL's own status string ("solved", "infeasible", ...).
    """

    case: str
    kind: str  # "dc" | "ac" | "socp" | "acpf"
    solver: str
    start: str
    solve_result: str
    objective: float
    wall_time: float
    n_vars: int
    n_cons: int
    iterations: int = -1
    jac_nonzeros: int = -1
    message: str = ""
    dispatch: pd.DataFrame = field(default_factory=pd.DataFrame)  # gen -> p,q,bounds
    voltages: pd.DataFrame = field(default_factory=pd.DataFrame)  # bus -> V,theta
    flows: pd.DataFrame = field(default_factory=pd.DataFrame)  # branch -> Pf,Qf,Pt,Qt,loading
    lmps: pd.DataFrame = field(default_factory=pd.DataFrame)  # bus -> lmp ($/MWh)

    @property
    def solved(self) -> bool:
        return self.solve_result == "solved"

    def to_json(self) -> dict:
        return {
            "case": self.case,
            "kind": self.kind,
            "solver": self.solver,
            "start": self.start,
            "solve_result": self.solve_result,
            "objective": self.objective,
            "wall_time": self.wall_time,
            "n_vars": self.n_vars,
            "n_cons": self.n_cons,
            "iterations": self.iterations,
            "jac_nonzeros": self.jac_nonzeros,
            "message": self.message,
            "dispatch": _records(self.dispatch, "gen"),
            "voltages": _records(self.voltages, "bus"),
            "flows": _records(self.flows, "branch"),
            "lmps": _records(self.lmps, "bus"),
        }


def _records(df: pd.DataFrame, index_name: str) -> list[dict]:
    if df is None or df.empty:
        return []
    out = df.reset_index()
    out = out.rename(columns={out.columns[0]: index_name})
    return out.to_dict(orient="records")
