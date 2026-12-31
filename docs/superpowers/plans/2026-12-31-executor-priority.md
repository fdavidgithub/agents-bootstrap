# Executor Priority Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** os pipelines Orca e herdr escolhem o executor por uma lista local e
passam para o próximo quando um está indisponível ou sem limite.

**Architecture:** só instruções, sem script. As duas skills recebem uma seção
idêntica, "Escolha do executor"; o disparo e o encerramento são próprios de
cada programa. O `AGENTS.md` aponta para a lista.

**Tech Stack:** Markdown; CLIs `orca`, `herdr-core`, `grok`, `codex`, `opencode`, `claude`.

**Spec:** `docs/superpowers/specs/2026-12-31-executor-priority-design.md`

## Global Constraints

- Arquivo: `<diretório-principal>/.agents-bootstrap/executors`, linhas `agente@modelo`.
- Não versionar, não distribuir pelo sync e não criar o arquivo automaticamente.
- Sem o arquivo: somente `opencode@opencode-go/deepseek-v4-pro`.
- Trocar só por agente ou modelo indisponível, ou por falta de limite, crédito ou cota.
- Nunca dois executores ativos na mesma worktree.
- Textos em português. Sem commit até o usuário pedir.

## Review Focus

- Sessão dentro de uma worktree: o arquivo é lido do diretório principal.
- Executor anterior deixou alterações sem commit: o próximo as preserva.
- Encerramento não confirmado: nenhum outro executor é iniciado.
- Teste que falha citando "limit" ou "quota" do próprio projeto: não troca.
- `orca agent models` lista só `default` para o Grok: isso não reprova o modelo.

Como são instruções, cada linha é conferida na Task 3, passo 2.

## Tasks

### Task 1: Skills dos pipelines

**Files:** Modify `shared/skills/orca-pipeline/SKILL.md`, `shared/skills/herdr-pipeline/SKILL.md`

**Produces:** seção `#### Escolha do executor`, idêntica nas duas skills, no
início da etapa 3; bloco `=== ENTREGA EXECUTOR ===`.

- [x] **Passo 1: seção comum**, com estas regras:
  - o diretório principal é a primeira entrada de `git worktree list --porcelain`;
  - formato, comentários, arquivo ausente e arquivo inválido, conforme o spec;
  - agente ausente ou modelo recusado: registrar o motivo e ir à próxima linha;
  - listagem que só traz `default` é inconclusiva: disparar com o modelo pedido;
  - falta de limite exige mensagem do próprio agente ou provedor, não de teste
    ou código do projeto; guardar o trecho literal;
  - confirmar o encerramento antes de iniciar outro; sem confirmação, parar;
  - uma tentativa por linha; lista esgotada: parar e relatar o motivo de cada uma;
  - as demais causas seguem a regra de parar e relatar.
- [x] **Passo 2: prompt do executor**, igual para todos os agentes. Acrescentar:

  ```text
  Outro executor pode ter começado este trabalho. Antes de editar, confira
  `git log develop..HEAD`, `git status` e `git diff`. Preserve o que já está
  feito, inclusive alterações sem commit, e continue do ponto em que parou.
  ```

  O texto é fixo porque, no Orca, `--retry-of` reaproveita a Task e o spec original.
- [x] **Passo 3: Orca.** Conferir com `orca agent installed --json` e
  `orca agent models --agent <agente> --json`. Disparar com `--agent <agente>
  --model <modelo>`. Na falta de limite: `worker-read` para a evidência,
  `worker-stop --dispatch <id> --json`, confirmar com `worker-show` e iniciar o
  próximo com:

  ```bash
  orca orchestration worker-start --environment local \
    --task <task_id> --retry-of <dispatch_id> \
    --worktree <seletor-worktree> \
    --agent <agente> --model <modelo> --json
  ```

  Guardar `task_id` e o novo `dispatch_id`. `stop_unknown` ou limite de três
  disparos do Orca: parar e relatar. `closedBy: user`: não reiniciar.
- [x] **Passo 4: herdr.** Conferir com `command -v <cli>`. Disparar com
  `herdr-core run --bg --name impl-<issue>-<n> --cwd <worktree>` seguido de:

  | Agente | Comando |
  | --- | --- |
  | grok | `grok --always-approve -m <modelo> -p "$(cat <arquivo-do-prompt>)"` |
  | codex | `codex exec --sandbox danger-full-access -m <modelo> "$(cat <arquivo-do-prompt>)"` |
  | opencode | `opencode run --model <modelo> --title "issue <issue>" "$(cat <arquivo-do-prompt>)"` |
  | claude | `claude -p --permission-mode bypassPermissions --model <modelo> "$(cat <arquivo-do-prompt>)"` |

  `<n>` é a posição na lista. Agente sem comando na tabela: registrar e pular.
  Confirmar o encerramento com `herdr-core wait` (`"reason": "exit"`) antes de
  `herdr-core rm`. Se o processo seguir vivo depois da mensagem de limite,
  encerrá-lo pelo comando que `herdr-core --help` indicar e confirmar.
- [x] **Passo 5: demais trechos.** Trocar OpenCode por "executor" na descrição,
  nos pré-requisitos, na tabela, nas etapas 3 e 4 e nas regras gerais, exceto
  no padrão sem arquivo e no comando próprio. Remover "nem troque de modelo".
  O relatório final informa o executor de cada parte e as trocas com o motivo.
- [x] **Passo 6: verificar**

  ```bash
  extract() { sed -n '/^#### Escolha do executor/,/^#### Disparo/p' "$1"; }
  diff <(extract shared/skills/orca-pipeline/SKILL.md) <(extract shared/skills/herdr-pipeline/SKILL.md)
  grep -rnE 'ENTREGA OPENCODE|nem troque de modelo' shared/
  ```

  Esperado: nenhuma saída, com `extract` não vazio. O disparo fica em `#### Disparo`.

### Task 2: AGENTS.md e README

**Files:** Modify `shared/AGENTS.md:95-133`, `README.md`

- [x] **Passo 1: `shared/AGENTS.md`.** Na tabela, a implementação passa a
  "Executor da lista" e "conforme `.agents-bootstrap/executors`". As regras
  descrevem a lista, o padrão sem arquivo e quando trocar. A exceção sem
  planejamento continua igual, trocando apenas "sempre do OpenCode" por
  "sempre do executor da lista".
- [x] **Passo 2: `README.md`.** Nova seção "Prioridade dos executores", antes de
  "Estrutura do repositório": caminho, exemplo, padrão sem arquivo, quando troca
  e a diferença entre Orca e herdr para agentes novos.
- [x] **Passo 3: verificar** com `grep -n 'deepseek-v4-pro' shared/AGENTS.md README.md`:
  só aparece como padrão sem arquivo ou no exemplo.

### Task 3: Conferência

- [x] **Passo 1: comandos reais.** Num repositório temporário, rodar os quatro
  comandos da tabela com um modelo disponível e o prompt "Responda apenas OK".
  Esperado: `OK` e saída 0. Agente sem limite ou sem login: anotar a mensagem
  real, sem tratar como aprovado.
- [x] **Passo 2: leitura por cenário.** Percorrer as duas skills com cada linha
  do Review Focus, mais arquivo ausente, linha malformada e lista esgotada.
  Cada caso leva a uma única ação; corrigir o texto onde não levar.
- [x] **Passo 3: regressão.** `python3 -m unittest discover -s tests` passa e
  `git status --short` mostra só os arquivos deste plano, além de
  `docs/application/`, que já estava pendente.

## Ajustes durante a execução

- O OpenCode sem limite trava sem mostrar erro: entraram o vigia do log (Orca) e
  `--print-logs` (herdr).
- O prompt do herdr vai em arquivo: entre aspas, o shell executaria as crases.
- No Orca, a troca distingue Dispatch parada, Task concluída e agente reprovado
  antes do primeiro disparo.
