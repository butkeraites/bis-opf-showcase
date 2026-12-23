# Issue tracker: Other (itens do Orca)

As issues e especificações deste repositório são itens do Orca, no bot BIS, o
dono do repositório. GitHub Issues não é o rastreador.

## Conventions

Rode `orca bot item <comando> --help` para as opções. Os comandos que escrevem
funcionam no chat do bot dono do item.

- **Create**: `orca bot item add --title "..." --description-file <arquivo> --done-means "..."`
- **Read**: `orca bot item show <n>`
- **List**: `orca bot item list` (`--all` inclui os fechados)
- **Comment**: `orca bot item comment <n> --text-file <arquivo>`
- **Edit / status**: `orca bot item set <n> --description-file <arquivo> --status planned|in-progress`
- **Link**: `orca bot item link <n> ...`
- **Close**: `orca bot item done <n> --note "..."`, ou `orca bot item cancel <n> --reason "..."`

Um worker despachado não escreve no item: informa o coordenador com
`orca orchestration`.

## When a skill says "publish to the issue tracker"

Crie um item, com o critério de pronto em `--done-means`.

## When a skill says "fetch the relevant ticket"

`orca bot item show <n>`.

## Pull requests as a triage surface

**PRs as a request surface: no.**
