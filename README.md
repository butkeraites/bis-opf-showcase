# bis-opf-showcase

**Optimal power flow in AMPL / amplpy — a BIS method demonstration.**

This repository is the companion to the BIS × AMPL showcase page. It shows how
BIS runs an optimization engagement end to end, using optimal power flow (OPF)
on public IEEE test systems as the worked example.

BIS's delivered track record is in *the method* — routing, scheduling, and
robust optimization, in production. **BIS has not delivered a utility or
power-systems engagement.** OPF is chosen precisely for that reason: with no
power client to point to, what you see is the method, executed rigorously on a
canonical problem, not a résumé. Every number below and on the page was computed
by the code in this repo, with open-source solvers, and can be reproduced from a
clean clone.

## What it does

Four formulations, written idiomatically in AMPL, driven from Python with
`amplpy` (no IDE, no `.run` files), and validated against the
[PGLib-OPF](https://github.com/power-grid-lib/pglib-opf) published baseline:

| Model | Class | Solver | File |
|---|---|---|---|
| DC-OPF | convex QP / LP | HiGHS | `model/dcopf.mod` |
| AC-OPF (polar) | nonconvex NLP | IPOPT (MUMPS) | `model/acopf.mod` |
| Jabr SOC relaxation | convex NLP | IPOPT | `model/socp.mod` |
| AC power flow | square system | IPOPT | `model/acpf.mod` |

## Reproduction (the honesty signal)

`make results` solves every case × model and writes `results/`. It reproduces
the PGLib PowerModels baseline objectives and SOC gaps:

| Case | AC objective | PGLib baseline | rel. error | SOC gap (ours / PGLib) |
|---|---:|---:|---:|---:|
| IEEE 14  |   2 178.08 |   2 178.1 | 9.0e-06 | 0.11% / 0.11% |
| IEEE 30  |   8 208.52 |   8 208.5 | 1.9e-06 | 18.84% / 18.84% |
| IEEE 57  |  37 589.34 |  37 589.0 | 9.0e-06 | 0.16% / 0.16% |
| IEEE 118 |  97 213.61 |  97 214.0 | 4.0e-06 | 0.90% / 0.91% |

An independent NumPy Newton power flow (`opf/powerflow.py`, which never calls
AMPL) confirms every AC solution satisfies Kirchhoff's laws to ≤3e-6 p.u., and
cross-checks `acpf.mod`. The "what DC misses" experiment hands each DC dispatch
to the true AC physics: on case118 four branches overload (worst 118%); on
case57 three bus voltages leave their band; case14 is honestly AC-feasible.

## Layout

```
model/     common.mod dcopf.mod acopf.mod socp.mod acpf.mod
opf/       matpower.py  (loader)   model.py  (amplpy driver)
           powerflow.py (independent Newton PF + residual)  result.py
data/      pglib/*.m   BASELINE.md  MODEL.tex  LICENSE-notes.md
scripts/   run_all.py  figures.py  build_page.py
results/   *.json  summary.csv  solver_config.json
figures/   *.svg   case14_layout.json
tests/     test_loader.py  test_reference.py  test_acpf.py
page/      template.html  index.html  artifact.html   (print CSS is inline in template.html)
```

## Run it

```bash
make install          # amplpy + open-source solver modules (highs, coin/ipopt)
make results          # solve, verify, write results/   (needs a license for 57/118)
make test             # loader + acceptance table + acpf cross-check + check tooling
make check            # tests + gitleaks on origin/main..HEAD (needs gitleaks)
make figures page     # regenerate the SVGs and assemble the page
```

case14 and case30 solve on the free demo AMPL. **case57 and case118 exceed the
demo's 300-variable nonlinear cap**; activate a free
[Community Edition](https://ampl.com/ce) license once:

```bash
python -m amplpy.modules activate <your-uuid>
```

## Tooling

Models, driver, and validation were built with the help of
[Claude Code](https://claude.com/claude-code); every formulation was checked
against the PGLib `MODEL.tex` and the published baseline before being committed.

## License

Code: MIT (see `LICENSE`). Test-case data: CC-BY-4.0 (see
`data/LICENSE-notes.md`).

## About BIS

Built by **BIS — Butkeraites Intelligent Solutions LLC**, an AI consulting firm in Kennesaw, Georgia
(Cobb County, Metro Atlanta). We build decision tools, AI lead generation and CRM automation for small
and mid-sized businesses.

- Website: [bisdecisions.com](https://bisdecisions.com)
- Optimal power flow showcase page: [bisdecisions.com/showcase/optimal-power-flow](https://bisdecisions.com/showcase/optimal-power-flow)
