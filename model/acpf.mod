# acpf.mod
# -----------------------------------------------------------------------------
# AC power flow (not an optimisation): the same pi-model physics as acopf.mod,
# but with the generator active dispatch and voltage set-points FIXED to a given
# schedule and no operating limits. The slack bus absorbs losses; load-bus
# voltages and branch flows are free to leave their bands. Assumes common.mod.
#
# This is the "hand the dispatch to reality" model behind Stage 5's "what DC
# misses": fix a DC dispatch here and read which branches overload and which
# voltages sag once the true AC physics is enforced. tests/ cross-check it
# against the independent NumPy Newton solver in opf/powerflow.py.
# -----------------------------------------------------------------------------

param p_set {GEN};   # fixed active dispatch (all but the slack generator)
param vset  {BUS};   # fixed voltage magnitude at generator buses

set GBUS = setof {k in GEN} gen_bus[k];   # generator buses (PV + slack)

param tr  {l in BRANCH} = tap[l] * cos(shift[l]);
param ti  {l in BRANCH} = tap[l] * sin(shift[l]);
param tm2 {l in BRANCH} = tap[l]^2;

# Voltages and reactive power are effectively unbounded so violations can appear.
var p     {GEN};
var q     {GEN};
var V     {BUS} >= 0.1;
var theta {BUS};

var Pf {l in BRANCH} =
      ( g[l] / tm2[l] ) * V[f_bus[l]]^2
    + ( ( -g[l]*tr[l] + b[l]*ti[l] )
          * V[f_bus[l]]*V[t_bus[l]]*cos(theta[f_bus[l]] - theta[t_bus[l]])
      + ( -b[l]*tr[l] - g[l]*ti[l] )
          * V[f_bus[l]]*V[t_bus[l]]*sin(theta[f_bus[l]] - theta[t_bus[l]]) ) / tm2[l];
var Qf {l in BRANCH} =
    - ( (b[l] + bc[l]/2) / tm2[l] ) * V[f_bus[l]]^2
    - ( ( -b[l]*tr[l] - g[l]*ti[l] )
          * V[f_bus[l]]*V[t_bus[l]]*cos(theta[f_bus[l]] - theta[t_bus[l]])
      - ( -g[l]*tr[l] + b[l]*ti[l] )
          * V[f_bus[l]]*V[t_bus[l]]*sin(theta[f_bus[l]] - theta[t_bus[l]]) ) / tm2[l];
var Pt {l in BRANCH} =
      g[l] * V[t_bus[l]]^2
    + ( ( -g[l]*tr[l] - b[l]*ti[l] )
          * V[t_bus[l]]*V[f_bus[l]]*cos(theta[t_bus[l]] - theta[f_bus[l]])
      + ( -b[l]*tr[l] + g[l]*ti[l] )
          * V[t_bus[l]]*V[f_bus[l]]*sin(theta[t_bus[l]] - theta[f_bus[l]]) ) / tm2[l];
var Qt {l in BRANCH} =
    - (b[l] + bc[l]/2) * V[t_bus[l]]^2
    - ( ( -b[l]*tr[l] + g[l]*ti[l] )
          * V[t_bus[l]]*V[f_bus[l]]*cos(theta[t_bus[l]] - theta[f_bus[l]])
      - ( -g[l]*tr[l] - b[l]*ti[l] )
          * V[t_bus[l]]*V[f_bus[l]]*sin(theta[t_bus[l]] - theta[f_bus[l]]) ) / tm2[l];

# Feasibility problem: no cost, just satisfy Kirchhoff.
minimize zero: 0;

subject to p_balance {i in BUS}:
    sum {k in GEN_AT[i]} p[k] - Pd[i] - Gs[i] * V[i]^2
      = sum {l in BR_FROM[i]} Pf[l] + sum {l in BR_TO[i]} Pt[l];
subject to q_balance {i in BUS}:
    sum {k in GEN_AT[i]} q[k] - Qd[i] + Bs[i] * V[i]^2
      = sum {l in BR_FROM[i]} Qf[l] + sum {l in BR_TO[i]} Qt[l];

# Fix the schedule: active power at every non-slack generator, voltage at gen buses.
subject to fix_p {k in GEN: gen_bus[k] != ref_bus}: p[k] = p_set[k];
subject to fix_v {i in GBUS}: V[i] = vset[i];
subject to ref_angle: theta[ref_bus] = 0;
