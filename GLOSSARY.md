# bis-opf-showcase

Fluxo de potência ótimo (OPF) em sistemas de teste públicos, como demonstração
do método da BIS.

## Language

**Caso** (`case`):
Um sistema de teste da PGLib-OPF: case14, case30, case57 ou case118.
_Avoid_: cliente, rede real

**DC-OPF**:
A aproximação convexa do OPF, com tensões em 1 p.u.

**AC-OPF**:
O OPF não convexo em coordenadas polares.

**SOC** (relaxação de Jabr):
A relaxação convexa do AC-OPF; seu objetivo é um limite inferior.
_Avoid_: aproximação

**Baseline**:
O objetivo publicado pela PGLib, contra o qual os resultados são reproduzidos.

**Resíduo**:
O maior desbalanço de potência numa barra, medido pelo verificador em NumPy,
sem AMPL.

**"What DC misses"**:
O experimento que entrega o despacho DC à física AC e conta as violações.

**Resultado publicado**:
Os arquivos versionados em `results/` e `figures/`, que a página mostra.

**Status `make-check`**:
O commit status que `make status` publica com o resultado do `make check`.
_Avoid_: check run, CI
