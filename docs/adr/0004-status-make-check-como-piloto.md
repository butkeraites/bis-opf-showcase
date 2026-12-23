# Status make-check publicado à mão, em piloto

**Contexto.** A plataforma comum quer o resultado da verificação visível no
commit do PR.

**Decisão.** Quem decidiu e quando: sem registro nas fontes do repositório.
`make status` publica o commit status
`make-check` com o `gh` já autenticado, sem token novo. Por 2 semanas a partir
do merge, um PR só é juntado com ele verde no último commit e quando o Renan
pedir. Não há trava do GitHub.

**Consequências.**
- A descrição só tem palavras fixas e contagens de testes.
- O check roda numa cópia limpa do commit, não na árvore de trabalho.
- Árvore suja ou commit fora do GitHub: nada é publicado.
- Um `success` pode conter testes pulados; a contagem aparece na descrição.
- Quem tem escrita no repositório pode publicar um status à mão: a garantia é
  a regra, não a ferramenta.

**Fontes.** `AGENTS.md`; `scripts/publish_status.py`.
