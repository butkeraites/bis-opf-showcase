"""Solver-independent AC power flow and residual checks (pure NumPy).

This module never calls AMPL. It exists to *verify* what AMPL returns and to run
the "what DC misses" experiment, so the validation does not lean on the same
tool that produced the answer.

  * ``residual`` — given an OPF solution (|V|, theta, and net injections), form
    the complex bus admittance matrix and measure the nodal power mismatch.
    A correct AC-OPF solution has max mismatch at the solver tolerance (~1e-8).
  * ``ac_power_flow`` — a Newton-Raphson AC power flow with the classic
    slack/PV/PQ typing. Fix the generator active dispatch and voltage set-points
    from a DC solution, solve the true physics, and read off the bus voltages
    and branch loadings the DC model could not see.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .matpower import Case


def build_ybus(case: Case) -> np.ndarray:
    """Complex bus admittance matrix with taps, shifts, line charging, shunts."""
    ids = list(case.bus.index)
    idx = {b: k for k, b in enumerate(ids)}
    n = len(ids)
    Y = np.zeros((n, n), dtype=complex)
    for _, br in case.branch.iterrows():
        f, t = idx[int(br.f_bus)], idx[int(br.t_bus)]
        ys = 1.0 / (br.r + 1j * br.x)
        bc = 1j * br.bc / 2.0
        tap = br.tap * np.exp(1j * br["shift"])
        Y[f, f] += (ys + bc) / (abs(tap) ** 2)
        Y[f, t] += -ys / np.conj(tap)
        Y[t, f] += -ys / tap
        Y[t, t] += ys + bc
    for b, row in case.bus.iterrows():
        Y[idx[b], idx[b]] += row.Gs + 1j * row.Bs
    return Y


def _injections(case: Case, pg: dict, qg: dict) -> tuple[np.ndarray, np.ndarray]:
    """Net (generation - load) active/reactive injection per bus, in bus order."""
    ids = list(case.bus.index)
    idx = {b: k for k, b in enumerate(ids)}
    p = -case.bus["Pd"].to_numpy(dtype=float).copy()
    q = -case.bus["Qd"].to_numpy(dtype=float).copy()
    for k, val in pg.items():
        p[idx[case.gen.loc[k, "gen_bus"]]] += val
    for k, val in qg.items():
        q[idx[case.gen.loc[k, "gen_bus"]]] += val
    return p, q


def residual(case: Case, vmag: pd.Series, theta: pd.Series, pg: dict, qg: dict) -> dict:
    """Max nodal power mismatch (p.u.) for a candidate solution — physics check."""
    ids = list(case.bus.index)
    Y = build_ybus(case)
    V = vmag.reindex(ids).to_numpy(dtype=float) * np.exp(1j * theta.reindex(ids).to_numpy(dtype=float))
    s_calc = V * np.conj(Y @ V)  # complex injections implied by the voltages
    p_spec, q_spec = _injections(case, pg, qg)
    dp = p_spec - s_calc.real
    dq = q_spec - s_calc.imag
    return {
        "max_p_mismatch": float(np.max(np.abs(dp))),
        "max_q_mismatch": float(np.max(np.abs(dq))),
    }


@dataclass
class PFResult:
    converged: bool
    iterations: int
    vmag: pd.Series
    theta: pd.Series
    flows: pd.DataFrame


def ac_power_flow(
    case: Case,
    pg: dict,
    vg_setpoint: dict,
    slack_bus: int | None = None,
    tol: float = 1e-10,
    max_iter: int = 50,
) -> PFResult:
    """Newton-Raphson AC power flow.

    ``pg`` fixes active generation per generator (the slack gen is free);
    ``vg_setpoint`` fixes |V| at generator buses (PV) and the slack. Load-bus
    voltages and every branch flow are outputs — free to leave their operating
    band, which is precisely what exposes a DC dispatch's blind spots.
    """
    ids = list(case.bus.index)
    idx = {b: k for k, b in enumerate(ids)}
    n = len(ids)
    Y = build_ybus(case)
    G, B = Y.real, Y.imag

    slack = slack_bus if slack_bus is not None else case.ref_bus
    gen_buses = set(int(b) for b in case.gen["gen_bus"].unique())
    pv = sorted(b for b in gen_buses if b != slack)
    pq = [b for b in ids if b not in gen_buses]

    # specified injections: P at pv+pq, Q at pq (aggregate gens per bus)
    p_spec = -case.bus["Pd"].to_numpy(dtype=float).copy()
    for k, val in pg.items():
        b = int(case.gen.loc[k, "gen_bus"])
        if b != slack:  # slack active power is a free variable
            p_spec[idx[b]] += val
    q_load = case.bus["Qd"].to_numpy(dtype=float)

    # initial state: flat angles, |V| = set-point at gens else 1.0
    Vm = np.ones(n)
    for b, v in vg_setpoint.items():
        Vm[idx[int(b)]] = v
    Va = np.zeros(n)

    pv_i = [idx[b] for b in pv]
    pq_i = [idx[b] for b in pq]
    pvpq = pv_i + pq_i

    converged, it = False, 0
    for it in range(1, max_iter + 1):
        V = Vm * np.exp(1j * Va)
        S = V * np.conj(Y @ V)
        # mismatch (P at pv+pq, Q at pq); slack P & gen Q are free
        dP = p_spec[pvpq] - S.real[pvpq]
        dQ = q_load[pq_i] * -1 - S.imag[pq_i]  # net Q at PQ buses = -Qd (no gen)
        mis = np.concatenate([dP, dQ])
        if np.max(np.abs(mis)) < tol:
            converged = True
            break
        J = _jacobian(Vm, Va, G, B, pvpq, pq_i)
        dx = np.linalg.solve(J, mis)
        Va[pvpq] += dx[: len(pvpq)]
        Vm[pq_i] += dx[len(pvpq) :]

    Vm_s = pd.Series(Vm, index=ids, name="V")
    Va_s = pd.Series(Va, index=ids, name="theta")
    flows = branch_flows(case, Vm * np.exp(1j * Va), idx)
    return PFResult(converged, it, Vm_s, Va_s, flows)


def _jacobian(Vm, Va, G, B, pvpq, pq_i):
    """Polar-form power-flow Jacobian for the [dP; dQ] / [dVa; dVm] system."""
    n = len(Vm)
    V = Vm * np.exp(1j * Va)
    # full derivatives of S = V .* conj(Y V)
    Y = G + 1j * B
    I = Y @ V
    diagV = np.diag(V)
    diagI = np.diag(I)
    diagVnorm = np.diag(V / np.abs(V))
    dS_dVm = diagV @ np.conj(Y @ diagVnorm) + np.conj(diagI) @ diagVnorm
    dS_dVa = 1j * diagV @ np.conj(diagI - Y @ diagV)

    npvpq, npq = len(pvpq), len(pq_i)
    J = np.zeros((npvpq + npq, npvpq + npq))
    J[:npvpq, :npvpq] = dS_dVa.real[np.ix_(pvpq, pvpq)]
    J[:npvpq, npvpq:] = dS_dVm.real[np.ix_(pvpq, pq_i)]
    J[npvpq:, :npvpq] = dS_dVa.imag[np.ix_(pq_i, pvpq)]
    J[npvpq:, npvpq:] = dS_dVm.imag[np.ix_(pq_i, pq_i)]
    return J


def branch_flows(case: Case, V: np.ndarray, idx: dict | None = None) -> pd.DataFrame:
    """Per-branch from/to complex power and apparent-power loading fraction."""
    ids = list(case.bus.index)
    idx = idx or {b: k for k, b in enumerate(ids)}
    rows = {}
    for bid, br in case.branch.iterrows():
        f, t = idx[int(br.f_bus)], idx[int(br.t_bus)]
        ys = 1.0 / (br.r + 1j * br.x)
        bc = 1j * br.bc / 2.0
        tap = br.tap * np.exp(1j * br["shift"])
        Yff = (ys + bc) / (abs(tap) ** 2)
        Yft = -ys / np.conj(tap)
        Ytf = -ys / tap
        Ytt = ys + bc
        If = Yff * V[f] + Yft * V[t]
        It = Ytf * V[f] + Ytt * V[t]
        Sf = V[f] * np.conj(If)
        St = V[t] * np.conj(It)
        smax = max(abs(Sf), abs(St))
        rows[bid] = {
            "f_bus": int(br.f_bus),
            "t_bus": int(br.t_bus),
            "Pf": Sf.real,
            "Qf": Sf.imag,
            "Pt": St.real,
            "Qt": St.imag,
            "rate_a": br.rate_a,
            "loading": smax / br.rate_a,
        }
    df = pd.DataFrame.from_dict(rows, orient="index")
    df.index.name = "branch"
    return df
