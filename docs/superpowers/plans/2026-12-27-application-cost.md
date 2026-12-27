# Application Cost Implementation Plan

**Goal:** skill que coleta o uso de tokens do repositório, acumula em CSV e gera
`docs/application/cost.md`.

**Architecture:** um script com coletores (Claude, OpenCode), mescla por chave e
relatório. O CSV é a fonte; o Markdown é derivado.

**Tech Stack:** Python 3, somente biblioteca padrão; testes com `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-27-application-cost-design.md`

## Global Constraints

- Nenhum pacote a instalar, nenhum venv.
- Bancos e transcripts de origem abertos só para leitura.
- Manter `scripts/cost_claude.sh` e `scripts/cost_opencode.sh`.
- Sem commit até o usuário pedir.

## Review Focus

- Repositório vizinho com prefixo igual (`app` e `app-2`) não entra na conta.
- Marcador de conflito no CSV interrompe sem alterar arquivos.
- Última linha truncada (sessão em andamento) não derruba a coleta.
- Execução dentro de uma worktree enxerga todas as sessões do repositório.
- Nenhuma fonte e nenhum histórico: erro, não relatório de custo zero.

## Tasks

- [x] **1. Script** — `shared/skills/application-cost/scripts/update_cost.py` e
  `prices.csv`; testes em `tests/test_update_cost.py` cobrindo a seção
  Verificação do design e o Review Focus. Rodar:
  `python3 -m unittest discover -s tests`.
- [x] **2. Skill e documentação** — `SKILL.md`, `README.md`,
  `shared/AGENTS.md`; remover `shared/application_cost.md`.
- [x] **3. Conferência real** — comparar com `scripts/cost_claude.sh` e
  `scripts/cost_opencode.sh` neste repositório.
