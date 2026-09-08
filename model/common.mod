# common.mod
# -----------------------------------------------------------------------------
# Sets, parameters, and data checks shared by every OPF model in this repo.
# All quantities are per-unit on baseMVA; opf/matpower.py performs the
# conversion and mirrors the check block below in Python, so a malformed case
# fails before AMPL is ever called.
#
# Formulation reference: Cain, O'Neill & Castillo (FERC, 2012) and the
# PGLib-OPF technical report (Babaeinejadsarookolaee et al., 2019), MODEL.tex.
# -----------------------------------------------------------------------------

set BUS;                       # bus (node) identifiers
set GEN;                       # generator identifiers
set BRANCH;                    # branch (line / transformer) identifiers

param baseMVA > 0;             # system power base (MVA)
param ref_bus;                 # angle reference (slack) bus

# ---- bus data ----------------------------------------------------------------
param Pd   {BUS};              # active power demand   (p.u.)
param Qd   {BUS};              # reactive power demand (p.u.)
param Gs   {BUS};              # shunt conductance     (p.u.)
param Bs   {BUS};              # shunt susceptance     (p.u.)
param Vmin {BUS} > 0;          # voltage magnitude lower bound (p.u.)
param Vmax {BUS};              # voltage magnitude upper bound (p.u.)
param bus_type {BUS};          # 3 = reference, 2 = PV, 1 = PQ (reference only)

# ---- generator data ----------------------------------------------------------
param gen_bus {GEN} in BUS;    # bus each generator is attached to
param Pmin {GEN};              # active power lower bound   (p.u.)
param Pmax {GEN};              # active power upper bound   (p.u.)
param Qmin {GEN};              # reactive power lower bound (p.u.)
param Qmax {GEN};              # reactive power upper bound (p.u.)
param c2 {GEN} >= 0;           # quadratic cost coeff (convex objective)
param c1 {GEN};                # linear cost coeff
param c0 {GEN};                # constant cost coeff
                               # cost coeffs are rebased to per-unit power basis

# ---- branch data (pi-model) --------------------------------------------------
param f_bus   {BRANCH} in BUS; # "from" bus
param t_bus   {BRANCH} in BUS; # "to" bus
param r       {BRANCH};        # series resistance (p.u.)
param x       {BRANCH};        # series reactance  (p.u.)
param bc      {BRANCH};        # total line charging susceptance (p.u.)
param tap     {BRANCH} > 0;    # off-nominal tap ratio, on the from side
param shift   {BRANCH};        # phase-shift angle (radians)
param rate_a  {BRANCH} > 0;    # apparent-power (thermal) limit (p.u.)
param angmin  {BRANCH};        # min angle difference theta_f - theta_t (radians)
param angmax  {BRANCH};        # max angle difference theta_f - theta_t (radians)

# ---- derived series admittance  y = 1/(r + j x) = g + j b --------------------
param g {l in BRANCH} = r[l] / (r[l]^2 + x[l]^2);   # series conductance
param b {l in BRANCH} = -x[l] / (r[l]^2 + x[l]^2);  # series susceptance (<= 0)

# ---- data checks (reviewers read these first) --------------------------------
check: baseMVA > 0;
check: ref_bus in BUS;                               # reference bus exists
check {k in GEN}: gen_bus[k] in BUS;                 # every gen at a known bus
check {k in GEN}: Pmin[k] <= Pmax[k];                # active limits ordered
check {k in GEN}: Qmin[k] <= Qmax[k];                # reactive limits ordered
check {i in BUS}: Vmin[i] <= Vmax[i];                # voltage band ordered
check {l in BRANCH}: angmin[l] <= angmax[l];         # angle band ordered
check {l in BRANCH}: rate_a[l] > 0;                  # positive thermal rating

# ---- index helpers -----------------------------------------------------------
set GEN_AT {i in BUS} = {k in GEN: gen_bus[k] == i};   # generators at bus i
set BR_FROM {i in BUS} = {l in BRANCH: f_bus[l] == i}; # branches leaving i
set BR_TO   {i in BUS} = {l in BRANCH: t_bus[l] == i}; # branches entering i
