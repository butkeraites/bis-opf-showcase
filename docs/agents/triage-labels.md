# Triage Labels

Os itens do Orca não têm labels. Quando uma skill manda aplicar um papel de
triagem, use o status.

| Papel na skill | No item do Orca |
|---|---|
| `needs-triage` | `planned`, sem especificação |
| `needs-info`, resposta do Renan | `--status needs-you --ask "..."` |
| `needs-info`, resposta de fora | `--status waiting --note "..."` |
| `ready-for-agent` | `planned`, com especificação e `done-means` |
| `ready-for-human` | `--status needs-you --ask "..."` |
| `wontfix` | `orca bot item cancel <n> --reason "..."` |
