---
name: herdr-pipeline
description: Somente para o Claude orquestrador (sessão principal, Opus) — o executor e os subagentes NÃO usam esta skill. Use quando o usuário pedir para implementar uma issue que passa por planejamento: orquestra o pipeline da seção "Distribuição de Papéis entre Modelos" do AGENTS.md (Opus planeja na worktree, um executor da lista de prioridade implementa disparado pelo herdr, Haiku verifica testes e documenta, Sonnet revisa e corrige) e entrega a PR sem merge.
managed-by: agents-bootstrap
source: shared/skills/herdr-pipeline/SKILL.md
---

# herdr-pipeline

> **Quem usa esta skill:** somente o agente que orquestra, ou seja, a sessão
> principal com o modelo Opus. Se você é o **executor** ou um
> **subagente** (Haiku, Sonnet), **não siga esta skill**. Siga apenas o pedido
> que recebeu.

Orquestra uma issue de ponta a ponta. O orquestrador planeja, dispara o executor
pelo herdr, delega verificação, documentação, revisão e correções a subagentes
com o modelo de cada etapa e entrega a PR pronta para o usuário decidir o merge.

Esta skill implementa a tabela "Distribuição de Papéis entre Modelos" do
`AGENTS.md`. Se as duas divergirem, vale o `AGENTS.md`.

## Pré-requisitos

-   O CLI do herdr é `~/.local/bin/herdr-core` (`herdr`/`hc` podem não estar no
    PATH). O serviço precisa estar no ar: `herdr-core server status`.
-   Os executores vêm da lista descrita em "Escolha do executor" (etapa 3).
-   Cada executor precisa poder editar arquivos e rodar comandos sem aprovação
    interativa, porque não há tela para aprovar. Os comandos da etapa 3 já
    cuidam disso, exceto no OpenCode: se a configuração dele tiver um bloco
    `permission` com `ask`, o executor trava ou recusa.
-   Os subagentes de modelo fixo são abertos pela ferramenta de agente do
    Claude, com o parâmetro de modelo (`sonnet`, `haiku`). Não é preciso
    arquivo de agente.
-   Os comandos do orquestrador têm limite de 600 s. Toda espera usa
    `--timeout` menor que isso.

## Etapas

| # | Etapa | Quem | Modelo |
| - | ----- | ---- | ------ |
| 1 | Planejamento: worktree, linha de base dos testes, spec, plano, handoff, PR de docs | orquestrador | Opus |
| 2 | Aprovação do plano | usuário | — |
| 3 | Implementação | executor da lista, via herdr | o da lista |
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
2.  **Linha de base dos testes.** Antes de qualquer documento, rode na worktree
    recém-criada (igual à `develop`) a suíte que `docs/guidelines/testing.md`
    manda rodar antes de abrir PR. Anote o comando, a contagem e as falhas já
    existentes. Isso vai para o handoff e é a referência da etapa 5.
3.  Leia a issue (`gh issue view <n>`) e escreva spec, plano e handoff na
    worktree, onde o projeto guarda esses documentos.
4.  Commit (sem trailer de sessão), push e abertura da PR com a skill
    `github`. **Quem planeja escreve o trailer:** o corpo da PR termina com
    `claude-session: <id-da-sessão-do-orquestrador>` seguido de
    `source: <owner>/<repositorio-da-sessão-do-orquestrador>` (última linha).
    O handoff informa esses valores e diz que eles devem ser mantidos.
5.  O handoff termina com uma seção **"Para o executor"**, contendo:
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

### 3. Implementação (executor via herdr)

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

Escreva o prompt do executor (abaixo) com a ferramenta de arquivos, num arquivo
fora da worktree. Não o coloque direto no comando: o shell executaria os trechos
entre crases. Confira se o agente da vez existe com `command -v <agente>` e
dispare-o sem tela interativa, dentro da worktree. `<n>` é a posição da linha na lista:

```bash
herdr-core run --bg --name impl-<issue>-<n> --cwd <worktree-absoluta> \
  <comando do agente>
```

| Agente | Comando |
| ------ | ------- |
| `grok` | `grok --always-approve -m <modelo> -p "$(cat <arquivo-do-prompt>)"` |
| `codex` | `codex exec --sandbox danger-full-access -m <modelo> "$(cat <arquivo-do-prompt>)"` |
| `opencode` | `opencode run --print-logs --log-level ERROR --model <modelo> --title "issue <issue>" "$(cat <arquivo-do-prompt>)"` |
| `claude` | `claude -p --permission-mode bypassPermissions --model <modelo> "$(cat <arquivo-do-prompt>)"` |

-   Agente fora da tabela conta como indisponível. Para usá-lo, é preciso
    acrescentar o comando dele aqui. Não invente flags.
-   Passe **sempre** o modelo da linha. Não omita a flag.
-   `--print-logs` é obrigatório no OpenCode: sem ele, a falta de limite não
    aparece na tela.
-   O Codex roda sem sandbox porque o `.git` da worktree fica no diretório
    principal, e o sandbox padrão impediria os commits.
-   `--name` precisa ser único entre os terminais vivos (`herdr-core ls`).
-   Use `--outlive-parent` só se o usuário quiser poder fechar o Claude
    durante a implementação. Sem ele, o executor morre junto com o
    orquestrador.
-   O usuário pode acompanhar com `herdr-core attach impl-<issue>-<n>` e sair
    com ctrl+\ sem interromper.

**Troca de executor** (só nos casos de "Escolha do executor"):

1.  Guarde a evidência: `herdr-core read impl-<issue>-<n> --lines 400 | tail -40`.
2.  Se o processo ainda estiver vivo, `herdr-core kill impl-<issue>-<n>`.
3.  Confirme com `herdr-core get impl-<issue>-<n> --json` que `state` é
    `finished`. Se não for, pare e relate.
4.  Dispare a próxima linha, com o mesmo prompt.

**Prompt do executor** (adapte só os campos entre `< >`):

```text
Você é o EXECUTOR da issue <issue>. Não há usuário nesta sessão: não faça
perguntas e não espere respostas. Se algo impedir seguir o plano, pare e
registre na entrega.

Trabalhe somente em <worktree-absoluta>, na branch <branch>, que já está
checada. A escolha entre branch e worktree já foi feita: não pergunte, não crie
outra branch ou worktree, não troque de branch.

O planejamento já existe. Leia e siga estritamente <caminho-do-handoff>,
<caminho-do-spec> e <caminho-do-plano>. Não implemente nada fora deles.
Não use as skills herdr-pipeline, brainstorming nem writing-plans. Você
implementa o plano: não o refaz, e não orquestra outros agentes.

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

Ao terminar, imprima exatamente este bloco como sua última saída:

=== ENTREGA EXECUTOR ===
Status: concluido | parcial | bloqueado
Commits: <hash curto — mensagem, um por linha>
Testes: <comando exato> -> <resultado: N passaram, M falharam>
Desvios do plano: <nenhum | lista>
Pendências: <nenhuma | lista>
=== FIM ENTREGA ===
```

**Esperar o fim:**

```bash
herdr-core wait impl-<issue>-<n> --timeout 60    # primeira espera
herdr-core wait impl-<issue>-<n> --timeout 540   # as seguintes
```

A primeira espera é curta para perceber logo um executor sem limite. A cada
retorno, leia a tela e veja se é um caso de troca de executor.

-   `"reason": "exit"` significa que terminou: siga para a etapa 4 com o
    `exit_code`.
-   `"reason": "timeout"` significa que ainda está trabalhando. Leia a tela
    (`herdr-core read impl-<issue>-<n> --lines 400 | tail -40`) para checar se não está parado
    numa pergunta, e espere de novo. Se estiver parado numa pergunta ou
    pedindo permissão, **não responda por ele**: relate ao usuário.
-   Não use `sleep`. O próprio `wait` faz a espera.

### 4. Conferência da entrega (orquestrador)

1.  `herdr-core read impl-<issue>-<n> --lines 400` e extraia o bloco entre
    `=== ENTREGA EXECUTOR ===` e `=== FIM ENTREGA ===`.
2.  Confira **na fonte**, não só no relato:
    -   `git -C <worktree> branch --show-current` é a branch da tarefa;
    -   `git -C <worktree> status --short` está limpo;
    -   `git -C <worktree> log --oneline develop..HEAD` bate com os commits
        relatados;
    -   nenhum commit caiu em `develop` ou no diretório principal.
3.  Se não for caso de troca de executor e o bloco estiver ausente, `exit_code` ≠ 0, o status for `parcial` ou
    `bloqueado`, ou se a conferência divergir, **pare e relate ao usuário**
    com a saída. Não corrija a implementação por conta própria.
4.  Limpe o terminal de cada executor usado: `herdr-core rm impl-<issue>-<n>`.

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
3.  Atualize o corpo da PR (`gh pr edit`) com o resumo da implementação, a
    versão nova e o plano de testes executado. **O trailer
    de quem planejou (`claude-session: <id>` seguido de `source: <repo>`)
    continua no final do corpo, sem alteração.**
4.  Relate ao usuário:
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
-   Qualquer bloqueio (permissão, falha de teste persistente, desvio do plano
    sem saída): pare e relate. Não improvise uma etapa fora da tabela.
