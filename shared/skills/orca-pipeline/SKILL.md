---
name: orca-pipeline
description: Somente para o Claude orquestrador (sessão principal, Opus, rodando dentro do Orca) — o executor (OpenCode) e os subagentes NÃO usam esta skill. Use quando o usuário pedir para implementar uma issue que passa por planejamento: orquestra o pipeline da seção "Distribuição de Papéis entre Modelos" do AGENTS.md (Opus planeja na worktree, OpenCode implementa como worker supervisionado do Orca, Haiku verifica testes e documenta, Sonnet revisa e corrige) e entrega a PR sem merge.
managed-by: agents-bootstrap
source: shared/skills/orca-pipeline/SKILL.md
---

# orca-pipeline

> **Quem usa esta skill:** somente o agente que orquestra, ou seja, a sessão
> principal com o modelo Opus. Se você é o **executor** (OpenCode, um worker
> com IDs de Task e Dispatch no prompt) ou um **subagente** (Haiku, Sonnet),
> **não siga esta skill**. Siga apenas o pedido que recebeu.

Orquestra uma issue de ponta a ponta. O orquestrador planeja, dispara o OpenCode
como worker supervisionado do Orca, delega verificação, documentação, revisão e
correções a subagentes com o modelo de cada etapa e entrega a PR pronta para o
usuário decidir o merge.

Esta skill implementa a tabela "Distribuição de Papéis entre Modelos" do
`AGENTS.md`. Se as duas divergirem, vale o `AGENTS.md`.

## Pré-requisitos

-   O CLI `orca` precisa estar no PATH e o runtime precisa estar no ar:
    `orca status` com `runtimeReachable: true`.
-   O orquestrador precisa estar rodando **dentro do Orca** (um chat ou um
    terminal do Orca). É assim que o Orca acorda o orquestrador quando o worker
    termina. Fora do Orca, pare e avise o usuário.
-   `orca agent installed --json` precisa listar o id `opencode`.
-   `orca agent models --agent opencode --json` precisa listar o modelo
    `opencode-go/deepseek-v4-pro`. Se não listar, pare e avise o usuário.
-   O OpenCode precisa poder editar arquivos e rodar comandos sem aprovação
    interativa. Se a configuração do OpenCode tiver um bloco `permission` com
    `ask`, o worker para num pedido que só uma pessoa pode responder.
-   Os subagentes de modelo fixo são abertos pela ferramenta de agente do
    Claude, com o parâmetro de modelo (`sonnet`, `haiku`). Não é preciso
    arquivo de agente.
-   Antes do primeiro comando `orca orchestration`, leia o guia com
    `orca skills get orchestration` (uma vez por sessão). Esta skill decide
    *o que* fazer. O guia decide *como* o CLI se comporta. Para os demais
    comandos, consulte `orca skills get orca-cli` ou `orca <comando> --help`.
    Não invente flags.
-   Textos com várias linhas (spec do worker, corpo da PR) vão em arquivo,
    escrito com a ferramenta de arquivos e passado por `--spec-file` ou
    `--body-file`. Não use heredoc (`<<`) com o `orca`: o shell pode travar.

## Etapas

| # | Etapa | Quem | Modelo |
| - | ----- | ---- | ------ |
| 1 | Planejamento: worktree, linha de base dos testes, spec, plano, handoff, PR de docs | orquestrador | Opus |
| 2 | Aprovação do plano | usuário | — |
| 3 | Implementação | OpenCode como worker do Orca | `opencode-go/deepseek-v4-pro` |
| 4 | Conferência da entrega | orquestrador | Opus |
| 5 | Verificação dos testes | subagente | Haiku |
| 6 | Documentação e versão | subagente | Haiku |
| 7 | Revisão (código, documentação e versão) | subagente | Sonnet |
| 8 | Correções da revisão | subagente | Sonnet |
| 9 | Push, atualização da PR e relatório | orquestrador | Opus |

### 1. Planejamento (Opus)

1.  **Worktree.** A pergunta entre branch e worktree da skill `git` já está
    respondida por esta skill: **sempre worktree**, criada pela skill
    `git-worktree`. Não pergunte. Orquestrador, executor e subagentes usam
    **a mesma worktree e a mesma branch** do começo ao fim.
2.  **Registro no Orca.** Confirme que o Orca enxerga a worktree e guarde o
    seletor dela:

    ```bash
    orca worktree show --worktree path:<worktree-absoluta> --json
    ```

    Use o `id` completo (`<repoId>::<caminho>`) como `<seletor-worktree>` nas
    etapas seguintes. Se o Orca não encontrar a worktree, rode
    `orca repo set --repo id:<repoId> --external-worktree-visibility show --json`
    (o `repoId` vem de `orca repo list --json`) e confira de novo. Se ainda
    assim não aparecer, pare e relate ao usuário. Não crie outra worktree com
    `orca worktree create`.
3.  **Linha de base dos testes.** Antes de qualquer documento, rode na worktree
    recém-criada (igual à `develop`) a suíte que `docs/guidelines/testing.md`
    manda rodar antes de abrir PR. Anote o comando, a contagem e as falhas já
    existentes. Isso vai para o handoff e é a referência da etapa 5.
4.  Leia a issue (`gh issue view <n>`) e escreva spec, plano e handoff na
    worktree, onde o projeto guarda esses documentos.
5.  Commit (sem trailer de sessão), push e abertura da PR com a skill
    `github`. **Quem planeja escreve o trailer:** o corpo da PR termina com
    `claude-session: <id-da-sessão-do-orquestrador>` seguido de
    `source: <owner>/<repositorio-da-sessão-do-orquestrador>` (última linha).
    O handoff informa esses valores e diz que eles devem ser mantidos.
6.  Vincule a issue e a PR à worktree e marque o andamento no card:

    ```bash
    orca worktree set --worktree <seletor-worktree> --issue <issue> --pr <pr> \
      --comment "plano pronto; aguardando aprovação" --json
    ```

    Se essa atualização falhar, siga em frente. Ela não faz parte da entrega.
7.  O handoff termina com uma seção **"Para o executor"**, contendo:
    -   caminho absoluto da worktree, branch e número da PR;
    -   o trailer da PR, que deve ser mantido sem alteração;
    -   a linha de base dos testes;
    -   as regras do executor (abaixo) e o formato da entrega.

### 2. Aprovação (usuário)

Apresente o plano em linguagem simples e **espere a aprovação explícita**.

-   A aprovação autoriza o orquestrador a seguir as etapas 3 a 9 sem perguntar
    de novo.
-   Sem aprovação, pare depois da etapa 1. Spec, plano e handoff são o
    entregável.
-   O merge nunca faz parte do pipeline: é sempre do usuário.

### 3. Implementação (OpenCode como worker do Orca)

Escreva o prompt do executor (abaixo) num arquivo fora da worktree, por exemplo
no scratchpad da sessão, e inicie o worker **na worktree existente**:

```bash
orca orchestration worker-start --environment local \
  --agent opencode \
  --model opencode-go/deepseek-v4-pro \
  --worktree <seletor-worktree> \
  --task-title "issue <issue>: implementação" \
  --spec-file <arquivo-do-prompt> \
  --json
```

-   Não passe `--name`, `--repo`, `--base-branch` nem `--setup`. Essas flags
    criam outra worktree, e a worktree já existe.
-   Passe **sempre** `--model opencode-go/deepseek-v4-pro`, como manda o
    `AGENTS.md`. Não omita a flag nem troque de modelo, mesmo se o disparo
    falhar.
-   Guarde o `dispatch_id` do recibo. Se o recibo trouxer `next`, siga o que
    ele diz.
-   Se o `worker-start` falhar, **não rode de novo**. Leia `failedStage`,
    consulte `orca skills get orchestration --reference references/recovery-and-cleanup.md`
    e relate ao usuário.
-   Atualize o card:
    `orca worktree set --worktree <seletor-worktree> --comment "OpenCode implementando" --json`.
-   O usuário pode acompanhar o worker pela aba dele no Orca.

**Prompt do executor** (adapte só os campos entre `< >`):

```text
Você é o EXECUTOR da issue <issue>. Não há usuário nesta sessão: não faça
perguntas, nem ao usuário nem ao coordenador (não use `orca orchestration ask`),
e não espere respostas. Se algo impedir seguir o plano, pare e registre na
entrega com Status: bloqueado.

Trabalhe somente em <worktree-absoluta>, na branch <branch>, que já está
checada. A escolha entre branch e worktree já foi feita: não pergunte, não crie
outra branch ou worktree, não troque de branch.

O planejamento já existe. Leia e siga estritamente <caminho-do-handoff>,
<caminho-do-spec> e <caminho-do-plano>. Não implemente nada fora deles.
Não use as skills orca-pipeline, herdr-pipeline, brainstorming nem
writing-plans. Você implementa o plano: não o refaz, e não orquestra outros
agentes nem inicia workers.

Regras:
- siga o AGENTS.md, as regras de commit da skill git e docs/guidelines/testing.md;
- escreva os testes junto com o código e rode-os durante o trabalho;
- faça commits na branch atual, sem trailer de sessão;
- não faça push, não abra nem edite PR, não faça merge;
- não altere o trailer da PR (claude-session: <id> e source: <repo>): ele pertence a quem planejou;
- não atualize a versão do projeto: isso é feito em outra etapa.

Ao terminar, encerre a Task com worker_done, como manda o preâmbulo da
Dispatch, e use exatamente este bloco como relatório:

=== ENTREGA OPENCODE ===
Status: concluido | parcial | bloqueado
Commits: <hash curto — mensagem, um por linha>
Testes: <comando exato> -> <resultado: N passaram, M falharam>
Desvios do plano: <nenhum | lista>
Pendências: <nenhuma | lista>
=== FIM ENTREGA ===
```

**Esperar o fim:** depois do `worker-start`, **encerre o seu turno**. O Orca
acorda o orquestrador quando o worker manda `worker_done` ou quando para sem
ele (uma `escalation` com `stopReason`).

-   Não use `sleep`, laços de espera nem `orca orchestration check` em script.
    Isso esconde a mensagem do orquestrador e o Orca não tem com o que acordá-lo.
-   Se o usuário perguntar do andamento, use
    `orca orchestration worker-show --dispatch <dispatch_id> --json` e
    `orca orchestration worker-read --dispatch <dispatch_id> --json`.
-   Se `worker-show` mostrar `observation.agentWait` (o worker está parado num
    pedido de permissão ou numa pergunta), ou se chegar uma `escalation`,
    **não responda por ele** nem digite no terminal dele: relate ao usuário.
    Para `stopReason: lost`, confira `worker-show` antes. O agente pode ainda
    estar rodando, e liveness `unverifiable` não autoriza repetir o trabalho.

### 4. Conferência da entrega (orquestrador)

1.  Leia o relatório do `worker_done` e extraia o bloco entre
    `=== ENTREGA OPENCODE ===` e `=== FIM ENTREGA ===`. Se o relatório não
    trouxer o bloco, procure na saída do worker:
    `orca orchestration worker-read --dispatch <dispatch_id> --limit 400 --json`.
2.  Confira **na fonte**, não só no relato:
    -   `git -C <worktree> branch --show-current` é a branch da tarefa;
    -   `git -C <worktree> status --short` está limpo;
    -   `git -C <worktree> log --oneline develop..HEAD` bate com os commits
        relatados;
    -   nenhum commit caiu em `develop` ou no diretório principal.
3.  Se o bloco estiver ausente, o worker tiver parado sem `worker_done`, o
    status for `parcial` ou `bloqueado`, ou se a conferência divergir, **pare e
    relate ao usuário** com a saída. Não corrija a implementação por conta
    própria.
4.  Um worker que terminou numa worktree existente fecha sozinho. Se
    `orca orchestration worker-list --environment local --json` trouxer `next`
    para ele, siga o que ele diz. Não feche a worktree.

### 5. Verificação dos testes (Haiku)

Subagente com modelo `haiku`, na worktree:

-   rode a suíte que `docs/guidelines/testing.md` manda rodar **antes de abrir
    PR**. O comando, o escopo e o que fica de fora (e2e, infra etc.) vêm desse
    documento, não desta skill. Camadas que exigem ambiente real só rodam se o
    plano pedir;
-   se o `testing.md` não definir o comando, pare e relate ao usuário em vez
    de adivinhar;
-   devolva o comando, a contagem e a saída das falhas **sem interpretar nem
    corrigir**.

O orquestrador compara com a linha de base da etapa 1. Falhas que não estavam
na linha de base vão para a revisão como achados.

### 6. Documentação e versão (Haiku)

Subagente com modelo `haiku`, na mesma worktree e mesma branch:

-   atualizar o que o plano manda documentar em `/docs`;
-   aplicar a skill `application-version`: o incremento é decidido pelo tipo da
    mudança, não pela quantidade de commits, então as correções da etapa 8 não
    mudam a versão;
-   commits na branch, sem trailer e sem push;
-   devolver os arquivos alterados e a versão antiga e a nova.

### 7. Revisão (Sonnet)

Subagente com modelo `sonnet`, na worktree. Entregue a ele os caminhos de spec,
plano e handoff, o diff `develop...HEAD` (código, documentação e versão) e o
resultado da etapa 5 com a linha de base. Peça:

-   conformidade com spec, plano e `AGENTS.md`, incluindo arquitetura, testes
    e idioma do código;
-   bugs de correção com cenário concreto de falha;
-   documentação coerente com o código e incremento de versão coerente com a
    skill `application-version`;
-   achados ordenados por severidade, com `arquivo:linha`;
-   nenhuma edição: só o relatório.

### 8. Correções (Sonnet)

Se houver achados confirmados, abra um subagente com modelo `sonnet` na mesma
worktree e mesma branch:

-   corrigir cada achado com teste que falha antes e passa depois;
-   se a correção mudar comportamento documentado, ajustar o documento junto;
-   commits na branch, sem trailer e sem push;
-   devolver o que foi corrigido, o que não foi e por quê.

Depois repita a etapa 5 (Haiku) e a etapa 7 (Sonnet). Faça no máximo
**2 rodadas** de revisão e correção. Se restar achado grave, pare e relate ao
usuário.

### 9. Push, PR e relatório (orquestrador)

1.  Confirme que a última verificação da etapa 5 não tem falhas fora da linha
    de base.
2.  `git -C <worktree> push`.
3.  Atualize o corpo da PR (`gh pr edit --body-file <arquivo>`) com o resumo da
    implementação, a versão nova e o plano de testes executado. **O trailer
    de quem planejou (`claude-session: <id>` seguido de `source: <repo>`)
    continua no final do corpo, sem alteração.**
4.  Marque o card para revisão:

    ```bash
    orca worktree set --worktree <seletor-worktree> --workspace-status in-review \
      --comment "PR pronta para revisão" --json
    ```

5.  Relate ao usuário:
    -   o link da PR;
    -   os commits;
    -   os testes com os números reais e a comparação com a linha de base;
    -   a versão;
    -   os achados corrigidos e os pendentes;
    -   os desvios do plano.

    Não declare concluído sem a verificação da etapa 5 ter passado. Não faça
    merge.

## Regras gerais

-   Uma issue, uma worktree, uma branch, uma PR, do planejamento ao fim.
-   O orquestrador não escreve código de produção. A implementação é do
    OpenCode, as correções são do subagente Sonnet, e a documentação e a
    versão são do subagente Haiku.
-   Saídas do OpenCode e dos subagentes são relatos a conferir, não fatos.
    Confira no git e nos testes antes de repassar.
-   Fale com o worker só pelos comandos de orquestração (`orchestration send`,
    `worker-read`, `worker-show`). Nunca use `orca terminal send` no terminal
    dele.
-   Qualquer bloqueio (permissão, falha de teste persistente, desvio do plano
    sem saída): pare e relate. Não improvise uma etapa fora da tabela.
