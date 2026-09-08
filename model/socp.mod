# socp.mod
# -----------------------------------------------------------------------------
# Jabr second-order-cone relaxation of AC-OPF (Jabr, 2006). Assumes common.mod.
#
# Lift to voltage products:  w_i = |V_i|^2,  c_ij = V_i V_j cos(theta_i-theta_j),
# s_ij = V_i V_j sin(theta_i-theta_j). The branch flows become LINEAR in
# (w, c, s), and the only nonconvexity, the identity c^2 + s^2 = w_i w_j, is
# relaxed to the convex rotated cone  c^2 + s^2 <= w_i w_j. The result is a
# convex program, so IPOPT's local optimum is global: it is a valid LOWER BOUND
# on the AC-OPF objective. The AC-minus-SOC gap certifies how close the AC
# solution is to global optimality (see results/*_socp.json).
# -----------------------------------------------------------------------------

param tr  {l in BRANCH} = tap[l] * cos(shift[l]);
param ti  {l in BRANCH} = tap[l] * sin(shift[l]);
param tm2 {l in BRANCH} = tap[l]^2;

# ---- lifted variables --------------------------------------------------------
var p {k in GEN} >= Pmin[k], <= Pmax[k];              # active dispatch
var q {k in GEN} >= Qmin[k], <= Qmax[k];              # reactive dispatch
var w {i in BUS} >= Vmin[i]^2, <= Vmax[i]^2;          # squared voltage magnitude
var c {BRANCH};                                       # V_i V_j cos(theta_ij)
var s {BRANCH};                                       # V_i V_j sin(theta_ij)

# ---- branch flows, now linear in (w, c, s) -----------------------------------
var Pf {l in BRANCH} =
      ( g[l] / tm2[l] ) * w[f_bus[l]]
    + ( (-g[l]*tr[l] + b[l]*ti[l]) / tm2[l] ) * c[l]
    + ( (-b[l]*tr[l] - g[l]*ti[l]) / tm2[l] ) * s[l];
var Qf {l in BRANCH} =
    - ( (b[l] + bc[l]/2) / tm2[l] ) * w[f_bus[l]]
    - ( (-b[l]*tr[l] - g[l]*ti[l]) / tm2[l] ) * c[l]
    + ( (-g[l]*tr[l] + b[l]*ti[l]) / tm2[l] ) * s[l];
var Pt {l in BRANCH} =
      g[l] * w[t_bus[l]]
    + ( (-g[l]*tr[l] - b[l]*ti[l]) / tm2[l] ) * c[l]
    + ( ( b[l]*tr[l] - g[l]*ti[l]) / tm2[l] ) * s[l];
var Qt {l in BRANCH} =
    - (b[l] + bc[l]/2) * w[t_bus[l]]
    - ( (-b[l]*tr[l] + g[l]*ti[l]) / tm2[l] ) * c[l]
    + ( ( g[l]*tr[l] + b[l]*ti[l]) / tm2[l] ) * s[l];

# ---- objective ---------------------------------------------------------------
minimize cost:
    sum {k in GEN} (c2[k] * p[k]^2 + c1[k] * p[k] + c0[k]);

# ---- nodal power balance (linear in the lifted variables) --------------------
subject to p_balance {i in BUS}:
    sum {k in GEN_AT[i]} p[k] - Pd[i] - Gs[i] * w[i]
      = sum {l in BR_FROM[i]} Pf[l] + sum {l in BR_TO[i]} Pt[l];
subject to q_balance {i in BUS}:
    sum {k in GEN_AT[i]} q[k] - Qd[i] + Bs[i] * w[i]
      = sum {l in BR_FROM[i]} Qf[l] + sum {l in BR_TO[i]} Qt[l];

# ---- Jabr rotated cone (the single convex relaxation) ------------------------
subject to jabr {l in BRANCH}:
    c[l]^2 + s[l]^2 <= w[f_bus[l]] * w[t_bus[l]];

# ---- apparent-power limits, both ends ----------------------------------------
subject to s_from {l in BRANCH}: Pf[l]^2 + Qf[l]^2 <= rate_a[l]^2;
subject to s_to   {l in BRANCH}: Pt[l]^2 + Qt[l]^2 <= rate_a[l]^2;

# ---- angle-difference limits (linear on the cos/sin lift) --------------------
subject to angle_max {l in BRANCH}: s[l] <= tan(angmax[l]) * c[l];
subject to angle_min {l in BRANCH}: s[l] >= tan(angmin[l]) * c[l];
