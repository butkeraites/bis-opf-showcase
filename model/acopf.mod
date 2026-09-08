# acopf.mod
# -----------------------------------------------------------------------------
# AC optimal power flow, full polar form. Assumes common.mod is already read.
#
# This is the nonconvex NLP that respects the true physics: reactive power,
# voltage magnitudes, losses, line charging, transformer taps and phase shifts,
# and apparent-power thermal limits at both ends of every branch. It reproduces
# the PGLib-OPF published baseline objective on every case (see results/).
#
# Branch pi-model with complex tap  T = tap * exp(j*shift)  on the from side.
# The from/to complex power injections follow the FERC / PowerModels convention
# (verified term-by-term against PGLib MODEL.tex):
#
#   S_ij = (Y* - j*bc/2) |V_i|^2 / |T|^2  -  Y* V_i V_j* / T          (from)
#   S_ji = (Y* - j*bc/2) |V_j|^2          -  Y* V_i* V_j / T*         (to)
#
# with series admittance Y = g + j*b (from common.mod). Expanded into real
# (P) and imaginary (Q) parts below.
# -----------------------------------------------------------------------------

# Complex-tap components and squared magnitude (defined params).
param tr  {l in BRANCH} = tap[l] * cos(shift[l]);
param ti  {l in BRANCH} = tap[l] * sin(shift[l]);
param tm2 {l in BRANCH} = tap[l]^2;

# ---- decision variables ------------------------------------------------------
var p     {k in GEN}  >= Pmin[k], <= Pmax[k];   # active dispatch   (p.u.)
var q     {k in GEN}  >= Qmin[k], <= Qmax[k];   # reactive dispatch (p.u.)
var V     {i in BUS}  >= Vmin[i], <= Vmax[i];   # voltage magnitude (p.u.)
var theta {BUS};                                # voltage angle     (radians)

# ---- branch power flows (defined variables from the pi-model) ----------------
# from-end active / reactive power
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

# to-end active / reactive power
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

# ---- objective: generation cost ($/h) ---------------------------------------
minimize cost:
    sum {k in GEN} (c2[k] * p[k]^2 + c1[k] * p[k] + c0[k]);

# ---- nodal power balance (Kirchhoff, with bus shunts) ------------------------
subject to p_balance {i in BUS}:
    sum {k in GEN_AT[i]} p[k] - Pd[i] - Gs[i] * V[i]^2
      = sum {l in BR_FROM[i]} Pf[l] + sum {l in BR_TO[i]} Pt[l];

subject to q_balance {i in BUS}:
    sum {k in GEN_AT[i]} q[k] - Qd[i] + Bs[i] * V[i]^2
      = sum {l in BR_FROM[i]} Qf[l] + sum {l in BR_TO[i]} Qt[l];

# ---- apparent-power (thermal) limits at both ends ----------------------------
subject to s_from {l in BRANCH}: Pf[l]^2 + Qf[l]^2 <= rate_a[l]^2;
subject to s_to   {l in BRANCH}: Pt[l]^2 + Qt[l]^2 <= rate_a[l]^2;

# ---- angle-difference limits -------------------------------------------------
subject to angle_diff {l in BRANCH}:
    angmin[l] <= theta[f_bus[l]] - theta[t_bus[l]] <= angmax[l];

# ---- angle reference ---------------------------------------------------------
subject to ref_angle: theta[ref_bus] = 0;
