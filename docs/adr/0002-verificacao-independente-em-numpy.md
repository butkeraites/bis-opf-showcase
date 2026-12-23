# Verificação independente em NumPy

**Contexto.** Validar uma solução com a mesma ferramenta que a produziu não
prova que o modelo está certo.

**Decisão.** `opf/powerflow.py` nunca chama o AMPL: mede o resíduo das soluções
AC e confere `model/acpf.mod` com um Newton-Raphson próprio. Quem decidiu e
quando: sem registro.

**Consequências.** Mudar o modelo pi num lado exige mudar no outro.

**Fontes.** `README.md`; docstrings de `opf/powerflow.py` e
`tests/test_acpf.py`.
