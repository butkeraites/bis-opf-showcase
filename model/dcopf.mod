# dcopf.mod
# -----------------------------------------------------------------------------
# DC optimal power flow: the linearised active-power dispatch.
# Assumes common.mod is already read (the driver reads common.mod first).
#
# Approximation: flat voltages (|V| = 1), no reactive power, no losses. Branch
# flow is linear in angles, so with the quadratic generator cost this is a
# convex QP (a pure LP when every c2 = 0, as in these IEEE cases). It is the
# workhorse of electricity-market clearing; here it is the screening model whose
# blind spots Stage 5 exposes against the true AC physics.
# -----------------------------------------------------------------------------

var p     {k in GEN} >= Pmin[k], <= Pmax[k];   # active dispatch (p.u.)
var theta {BUS};                               # bus voltage angle (radians)

# DC branch flow, defined variable. The DC susceptance is the true series
# susceptance magnitude -b = x/(r^2+x^2), where b = Im(1/(r+jx)) = -x/(r^2+x^2)
# (see common.mod); this is NOT the textbook 1/x
# (they differ on branches with appreciable resistance). Following the standard
# DC-power-flow / PowerModels convention, the off-nominal tap is dropped in the
# linearised flow while the phase shift is kept. Matching the published PGLib DC
# baseline pins these choices: 1/x or a retained tap raises case30's error ~1000x.
var f {l in BRANCH} =
    (-b[l]) * (theta[f_bus[l]] - theta[t_bus[l]] - shift[l]);

minimize cost:
    sum {k in GEN} (c2[k] * p[k]^2 + c1[k] * p[k] + c0[k]);

# Nodal active-power balance: injection - demand - shunt = net flow out.
subject to balance {i in BUS}:
    sum {k in GEN_AT[i]} p[k] - Pd[i] - Gs[i]
      = sum {l in BR_FROM[i]} f[l] - sum {l in BR_TO[i]} f[l];

# Thermal limits on the (active-only) branch flow, both directions.
subject to flow_max {l in BRANCH}:  f[l] <=  rate_a[l];
subject to flow_min {l in BRANCH}: -rate_a[l] <= f[l];

# Angle-difference limits (present in PGLib; slack in typical operations).
subject to angle_diff {l in BRANCH}:
    angmin[l] <= theta[f_bus[l]] - theta[t_bus[l]] <= angmax[l];

# Angle reference.
subject to ref_angle: theta[ref_bus] = 0;
