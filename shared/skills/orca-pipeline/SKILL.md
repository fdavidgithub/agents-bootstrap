---
name: orca-pipeline
description: Somente para o Claude orquestrador (sessão principal, Opus, rodando dentro do Orca) — o executor e os subagentes NÃO usam esta skill. Use quando o usuário pedir para implementar uma issue que passa por planejamento: orquestra o pipeline da seção "Distribuição de Papéis entre Modelos" do AGENTS.md (Opus planeja na worktree, um executor da lista de prioridade implementa como worker supervisionado do Orca, Haiku verifica testes e documenta, Sonnet revisa e corrige) e entrega a PR sem merge.
managed-by: agents-bootstrap
source: shared/skills/orca-pipeline/SKILL.md
---

# orca-pipeline

> **Quem usa esta skill:** somente o agente que orquestra, ou seja, a sessão
> principal com o modelo Opus. Se você é o **executor** (um worker
> com IDs de Task e Dispatch no prompt) ou um **subagente** (Haiku, Sonnet),
> **não siga esta skill**. Siga apenas o pedido que recebeu.

Orquestra uma issue de ponta a ponta. O orquestrador planeja, dispara o executor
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
-   Os executores vêm da lista descrita em "Escolha do executor" (etapa 3).
-   Cada executor precisa poder editar arquivos e rodar comandos sem aprovação
    interativa. Se a configuração dele exigir aprovação (no OpenCode, um bloco
    `permission` com `ask`), o worker para num pedido que só uma pessoa pode
    responder.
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
| 3 | Implementação | executor da lista, como worker do Orca | o da lista |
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

### 3. Implementação (executor como worker do Orca)

#### Escolha do executor

A lista de prioridade fica em `.agents-bootstrap/executors`, no **diretório
principal** do projeto: a primeira entrada de `git worktree list --porcelain`.
Não procure o arquivo na worktree da tarefa, porque ele não é versionado e não
aparece lá. Uma linha por executor, da maior para a menor prioridade:

```text
# comentário
grok@grok-4.7
opencode@opencode-go/deepseek-v4-pro
```

-   O agente vem antes do primeiro `@`, sem diferenciar maiúsculas de
    minúsculas. O modelo é todo o resto. Ignore linhas vazias e iniciadas por `#`.
-   **Sem o arquivo**, a lista é só `opencode@opencode-go/deepseek-v4-pro`.
    Não crie o arquivo.
-   Arquivo sem nenhuma linha válida, ou com linha sem agente ou sem modelo:
    pare e avise o usuário antes de disparar.

Leia a lista uma vez por issue e comece pela primeira linha. Cada linha é
tentada **uma vez**, sempre com o modelo indicado nela. Passe para a próxima
somente nestes casos:

-   **Indisponível:** o agente não está instalado, não tem comando de disparo,
    está sem login, ou o modelo não existe ou foi recusado. Uma listagem de
    modelos que só traz `default` é inconclusiva: dispare com o modelo pedido.
-   **Sem limite:** o próprio agente ou provedor informou limite de uso, cota
    ou crédito esgotado. Guarde o trecho literal da mensagem. Texto parecido
    vindo de teste, log ou código do projeto não conta. Limite de requisições
    momentâneo, que o agente supera sozinho, também não.

**O OpenCode sem limite não encerra nem mostra o erro:** fica parado, e a
mensagem (`usage limit reached`) só vai para o log. Siga a detecção descrita em
"Disparo".

Antes de iniciar o próximo, encerre o executor atual e **confirme que ele
parou**. Sem essa confirmação, pare e relate: nunca pode haver dois executores
na mesma worktree. Não descarte nem faça commit do que ele deixou. O próximo
continua na mesma worktree e branch, com o mesmo prompt.

Qualquer outra causa (teste falhando, plano bloqueado, pedido de permissão,
parada sem motivo claro) **não** troca de executor: pare e relate. Se a lista
acabar, pare e relate o motivo de cada linha.

#### Disparo

1.  Confira a linha da vez: `orca agent installed --json` precisa listar o
    agente, e `orca agent models --agent <agente> --json`, o modelo.
2.  **Somente se o agente for `opencode`**, inicie antes do worker um vigia do
    log, como comando em segundo plano da ferramenta de shell (o fim dele
    acorda o orquestrador). `<provedor>` é a parte do modelo antes da `/`:

    ```bash
    tail -n0 -F ~/.local/share/opencode/log/opencode.log \
      | grep -m1 -iE 'level=ERROR.*providerID=<provedor> .*(limit reached|quota|insufficient|credit)'
    ```

    Use o maior tempo limite que a ferramenta permitir. Se o vigia expirar com
    o worker ainda ativo, inicie outro. Encerre-o quando o worker terminar.
3.  Escreva o prompt do executor (abaixo) num arquivo fora da worktree, por
    exemplo no scratchpad da sessão, e inicie o worker **na worktree existente**:

    ```bash
    orca orchestration worker-start --environment local \
      --agent <agente> \
      --model <modelo> \
      --worktree <seletor-worktree> \
      --task-title "issue <issue>: implementação" \
      --spec-file <arquivo-do-prompt> \
      --json
    ```

-   Não passe `--name`, `--repo`, `--base-branch` nem `--setup`. Essas flags
    criam outra worktree, e a worktree já existe.
-   Passe **sempre** `--model` com o modelo da linha. Não omita a flag.
-   Guarde o `task_id` e o `dispatch_id` do recibo. Se o recibo trouxer `next`,
    siga o que ele diz.
-   Se o `worker-start` falhar, leia `failedStage` e consulte
    `orca skills get orchestration --reference references/recovery-and-cleanup.md`.
    Só passe para a próxima linha se a falha provar que o agente ou o modelo
    está indisponível. Nos demais casos, **não rode de novo**: relate ao usuário.
-   Atualize o card:
    `orca worktree set --worktree <seletor-worktree> --comment "<agente> implementando" --json`.
-   O usuário pode acompanhar o worker pela aba dele no Orca.

**Troca de executor** (só nos casos de "Escolha do executor"). Se nenhum worker
foi iniciado ainda, comece pelo passo 3:

1.  Guarde a evidência: a linha do vigia ou
    `orca orchestration worker-read --dispatch <dispatch_id> --json`. O log do
    OpenCode é comum a todas as sessões da máquina. Confira de quem é o erro
    com o `session.id` da linha:

    ```bash
    opencode db "select directory from session where id='<session.id>'"
    ```

    Se o diretório não for o da worktree, o erro é de outra sessão: reinicie o
    vigia e não troque. Não use `activity: working` do `worker-show` como prova
    de avanço: um OpenCode sem limite também aparece assim.
2.  Se `worker-show` ainda não mostrar `liveness: exited`, rode
    `orca orchestration worker-stop --dispatch <dispatch_id> --json` e confira
    de novo. Com `stop_unknown` ou sem `exited`, pare e relate.
3.  Repita os passos 1 e 2 de "Disparo" para a próxima linha, **inclusive o
    vigia**, se ela for do OpenCode.
4.  Inicie o próximo conforme o estado da Task:
    -   **Nenhum worker foi iniciado** (a linha anterior foi reprovada na
        conferência) **ou a Task terminou como `succeeded`**: use o
        `worker-start` do passo 3 de "Disparo", com `--spec-file`.
    -   **A Dispatch parou ou falhou**: continue na mesma Task. O prompt
        original é reaproveitado:

        ```bash
        orca orchestration worker-start --environment local \
          --task <task_id> --retry-of <dispatch_id> \
          --worktree <seletor-worktree> \
          --agent <agente> --model <modelo> --json
        ```

    O `task_id` e o `dispatch_id` do novo recibo substituem os anteriores.

-   Se a escalation trouxer `closedBy: user`, foi o usuário que fechou o
    worker: não inicie outro.
-   Depois de três disparos seguidos que falham, o Orca bloqueia a Task. Não
    contorne com outra Task ou Run: pare e relate.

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

Outro executor pode ter começado este trabalho. Antes de editar, confira
`git log develop..HEAD`, `git status` e `git diff`. Preserve o que já está
feito, inclusive alterações sem commit, e continue do ponto em que parou.

Regras:
- siga o AGENTS.md, as regras de commit da skill git e docs/guidelines/testing.md;
- escreva os testes junto com o código e rode-os durante o trabalho;
- faça commits na branch atual, sem trailer de sessão;
- não faça push, não abra nem edite PR, não faça merge;
- não altere o trailer da PR (claude-session: <id> e source: <repo>): ele pertence a quem planejou;
- não atualize a versão do projeto: isso é feito em outra etapa.

Ao terminar, encerre a Task com worker_done, como manda o preâmbulo da
Dispatch, e use exatamente este bloco como relatório. Use `--outcome succeeded`
para Status concluido e `--outcome failed` para parcial ou bloqueado:

=== ENTREGA EXECUTOR ===
Status: concluido | parcial | bloqueado
Commits: <hash curto — mensagem, um por linha>
Testes: <comando exato> -> <resultado: N passaram, M falharam>
Desvios do plano: <nenhum | lista>
Pendências: <nenhuma | lista>
=== FIM ENTREGA ===
```

**Esperar o fim:** depois do `worker-start`, **encerre o seu turno**. O Orca
acorda o orquestrador quando o worker manda `worker_done` ou quando para sem
ele (uma `escalation` com `stopReason`). No OpenCode, o vigia do log também
acorda. Em qualquer parada, veja primeiro se é um caso de troca de executor.

-   Não use `sleep`, laços de espera nem `orca orchestration check` em script.
    Isso esconde a mensagem do orquestrador e o Orca não tem com o que acordá-lo.
-   Se o usuário perguntar do andamento, use
    `orca orchestration worker-show --dispatch <dispatch_id> --json` e
    `orca orchestration worker-read --dispatch <dispatch_id> --json`.
-   Se `worker-show` mostrar `observation.agentWait` (o worker está parado num
    pedido de permissão ou numa pergunta), ou se chegar uma `escalation`
    que não seja caso de troca de executor, **não responda por ele** nem digite no terminal dele: relate ao usuário.
    Para `stopReason: lost`, confira `worker-show` antes. O agente pode ainda
    estar rodando, e liveness `unverifiable` não autoriza repetir o trabalho.

### 4. Conferência da entrega (orquestrador)

1.  Leia o relatório do `worker_done` e extraia o bloco entre
    `=== ENTREGA EXECUTOR ===` e `=== FIM ENTREGA ===`. Se o relatório não
    trouxer o bloco, procure na saída do worker:
    `orca orchestration worker-read --dispatch <dispatch_id> --limit 400 --json`.
2.  Confira **na fonte**, não só no relato:
    -   `git -C <worktree> branch --show-current` é a branch da tarefa;
    -   `git -C <worktree> status --short` está limpo;
    -   `git -C <worktree> log --oneline develop..HEAD` bate com os commits
        relatados;
    -   nenhum commit caiu em `develop` ou no diretório principal.
3.  Se não for caso de troca de executor e o bloco estiver ausente, o worker tiver parado sem `worker_done`, o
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
    -   os desvios do plano;
    -   quem implementou (`agente@modelo`) e cada troca de executor, com o
        motivo e o trecho da mensagem.

    Não declare concluído sem a verificação da etapa 5 ter passado. Não faça
    merge.

## Regras gerais

-   Uma issue, uma worktree, uma branch, uma PR, do planejamento ao fim.
-   O orquestrador não escreve código de produção. A implementação é do
    executor da lista, as correções são do subagente Sonnet, e a documentação e a
    versão são do subagente Haiku.
-   Saídas do executor e dos subagentes são relatos a conferir, não fatos.
    Confira no git e nos testes antes de repassar.
-   Fale com o worker só pelos comandos de orquestração (`orchestration send`,
    `worker-read`, `worker-show`). Nunca use `orca terminal send` no terminal
    dele.
-   Qualquer bloqueio (permissão, falha de teste persistente, desvio do plano
    sem saída): pare e relate. Não improvise uma etapa fora da tabela.
