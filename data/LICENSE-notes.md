# Data provenance and licenses

## Test cases — PGLib-OPF v21.07

`pglib/pglib_opf_case{14,30,57,118}_ieee.m` are taken verbatim from the
[IEEE PES Power Grid Library — Optimal Power Flow](https://github.com/power-grid-lib/pglib-opf),
release **v21.07**, "Typical Operations" benchmark group.

The IEEE test-case data these files derive from is distributed under the
**Creative Commons Attribution 4.0 International (CC-BY-4.0)** license
(Copyright © 1999 Richard D. Christie, University of Washington; see each file's
header). `pglib/LICENSE` is the license text shipped with the PGLib archive.

PGLib is chosen as the primary data source because it ships curated limits —
angle-difference bounds and thermal ratings on every branch — and a published
baseline table to reproduce against.

## External reference — PGLib BASELINE.md

`BASELINE.md` is the PGLib-OPF published baseline table (solved with
[PowerModels.jl](https://github.com/lanl-ansi/PowerModels.jl) + IPOPT). It is
the external reference the reproduction tests check against: our AC, DC, and SOC
objectives must match the "Typical Operating Conditions" rows. `MODEL.tex` is
PGLib's own AC-OPF formulation, against which `model/acopf.mod` was verified
term by term.

## Formulation conventions

- **AC-OPF** follows the FERC / PowerModels polar convention (branch pi-model,
  complex tap on the from side, apparent-power limits at both ends).
- **DC-OPF** uses the true series susceptance `Im(1/(r+jx))` and drops the
  off-nominal tap in the linearised flow (the standard DC-power-flow /
  PowerModels convention). Matching PGLib's published DC column pins this choice.
- **Angle-difference limits** come from PGLib (±30° here); older raw MATPOWER
  cases omit them. Each reproduction row uses the PGLib limits.

## What is *not* committed

MATPOWER's own `case*.m` files and Octave `rundcopf`/`runopf` cross-checks are
not included: this build reproduces PGLib's published PowerModels baseline
instead, which needs no MATLAB/Octave toolchain. All solves here use only
open-source solvers so every number is reproducible from a clean clone.
