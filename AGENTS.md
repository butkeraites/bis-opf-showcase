# bis-opf-showcase

Fluxo de potência ótimo em AMPL/amplpy sobre casos públicos da PGLib-OPF: uma
demonstração do método da BIS. O dono é o bot BIS. Nada de app é publicado a
partir deste repositório.

## Verificação

```
make check
```

Roda os testes e o gitleaks (`origin/main..HEAD`); não há linter. O gitleaks só
vê o que já está em commit. Se o `ipopt` não puder executar na máquina, os
testes que dependem dele são pulados e listados na saída com o motivo.

## Regra do piloto de status

Por 2 semanas a partir do merge do PR que criou este arquivo:

- um PR só é juntado com o status `make-check` verde no **último** commit;
- e só quando o Renan pedir.

É regra, não trava do GitHub. `make status` roda o `make check` e publica o
status no commit atual, que precisa estar limpo e já no GitHub. O status não é
escrito à mão.

## Regras duras

- **Repositório público.** Tudo o que entra em código, doc, commit ou PR é lido
  por qualquer pessoa.
- **Nada inventado:** nenhum cliente, método ou número. Todo número vem do
  código deste repositório ou de fonte citada.
- **Nada de segredos**, inclusive licença do AMPL.
- **Resultados publicados:** `results/` e `figures/` não mudam sem avisar antes.
  `make results`, `make figures` e `make clean` reescrevem ou apagam esses
  arquivos.

## Onde ler

- [README.md](README.md): o que o projeto faz e como reproduzir.
- [GLOSSARY.md](GLOSSARY.md): antes de nomear algo em código, teste ou doc.
- [docs/adr/](docs/adr/): decisões já registradas. Se a mudança contradiz um
  ADR, diga qual.

O corpo do PR segue
[.github/pull_request_template.md](.github/pull_request_template.md).

## Agent skills

### Issue tracker

Other: itens do Orca. Veja `docs/agents/issue-tracker.md`.

### Triage labels

Sem labels: status do item. Veja `docs/agents/triage-labels.md`.

### Domain docs

Single-context, na raiz. Veja `docs/agents/domain.md`.
