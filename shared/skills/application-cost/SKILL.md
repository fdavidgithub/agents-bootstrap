---
name: application-cost
description: Use quando pedirem para atualizar, levantar ou consultar o custo da aplicação — tokens e custo estimado das sessões do Claude Code e do OpenCode neste repositório — e gerar o relatório em docs/application/cost.md.
managed-by: agents-bootstrap
source: shared/skills/application-cost/SKILL.md
---

# application-cost

Coleta o uso de tokens das sessões do repositório, acumula o histórico em CSV e
gera o relatório de custo. Os números vêm do script, não de estimativa do agente.

## Pré-requisitos

-   `python3` (3.9 ou mais novo), só com a biblioteca padrão: não instale
    pacotes nem crie venv.
-   `git` é opcional, mas é o que permite reconhecer worktrees.

## Uso

Rode **a partir da raiz do projeto** (o caminho do script é relativo a esta
skill):

```bash
python3 scripts/update_cost.py
```

Para outro diretório, use `--dir RAIZ`. O script grava dois arquivos:

| Arquivo                           | Papel                                                    |
| --------------------------------- | -------------------------------------------------------- |
| `docs/application/cost_usage.csv` | Histórico acumulado; é a fonte dos dados                  |
| `docs/application/cost.md`        | Relatório, regerado por completo a partir do CSV          |

Depois de rodar, informe ao usuário o total, o período e todos os avisos
(coleta parcial, modelo sem preço). Não edite o `cost.md` à mão.

## Regras do histórico

-   **Nunca apague nem recrie o `cost_usage.csv`.** O Claude Code remove
    transcripts antigos (por padrão, após 30 dias), e o CSV passa a ser o único
    registro deles. Pelo mesmo motivo, atualize pelo menos uma vez por mês.
-   Rodar de novo não duplica: a chave é ferramenta, sessão, modelo, mês e
    tarifa, e vale a linha com mais mensagens.
-   **Conflito de merge no CSV:** mantenha as linhas dos dois lados, remova só
    os marcadores e rode o script; as chaves repetidas são unificadas. Conflito
    no `cost.md` se resolve rodando o script.

## Preços

Ficam em `prices.csv`, nesta skill, em US$ por 1 milhão de tokens. O custo do
Claude é calculado a cada relatório, então corrigir um preço corrige também os
meses anteriores.

-   `tarifa`: `padrao`, `longa` (prompt acima de 100 mil tokens, contando cache)
    ou `rapida` (modo rápido). Sem linha `longa`, vale a `padrao`.
-   `vigente_desde`: `AAAA-MM`; vazio vale desde o lançamento. **Se um preço
    mudar, acrescente uma linha com o novo mês**, sem alterar a antiga.
-   Se o relatório apontar modelo "sem preço", consulte a página oficial na
    coluna `fonte` e avise o usuário. Não invente o valor. A correção deve ser
    feita no repositório `agents-bootstrap`: a cópia em `.agents-bootstrap/` é
    sobrescrita pelo sync.

## Limitações

-   O custo do Claude é o equivalente a preço de API, não o valor pago em
    assinatura. O do OpenCode é o que ele próprio registra.
-   Só entram sessões da máquina em que o script roda. Outra máquina ou pessoa
    pode rodar também: os dados se somam no mesmo CSV.
-   Sessões apagadas antes da primeira coleta não são recuperáveis.
-   Worktrees já removidas são reconhecidas pelo caminho: dentro do repositório,
    em `~/orca/workspaces/<repo>/` ou em `~/.herdr/worktrees/<repo>/`. Em outros
    lugares não entram, e dois repositórios com o mesmo nome de pasta se
    misturam nesses dois caminhos.
-   Ficam de fora buscas na web cobradas à parte, o adicional por inferência
    restrita aos EUA e as demais ferramentas (Codex, Grok, Kilo).
-   O CSV guarda IDs de sessão, modelos, tokens e custos, nunca conversas nem
    caminhos. Em repositório público, esses dados ficam visíveis.
