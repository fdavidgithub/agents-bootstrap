---
name: github
description: Use em qualquer interação com o GitHub — criar ou consultar issues, abrir Pull Request — via GitHub CLI (gh), incluindo o trailer obrigatório com a sessão do agente no corpo da issue e da PR.
managed-by: agents-bootstrap
source: shared/skills/github/SKILL.md
---

# github

Use sempre o GitHub CLI (`gh`) para interagir com o GitHub. Nunca acesse a API
diretamente nem construa URLs manualmente.

## Criar issue

```bash
gh issue create --title "título" --body "$(cat <<'EOF'
descrição

<agente>-session: <id-da-sessao>
source: <owner>/<repositorio-da-sessao>
EOF
)"
```

O corpo da issue termina com o trailer da sessão do agente e o repositório de
origem da sessão (ver abaixo).

## Implementar uma issue

Antes de iniciar a implementação, consulte os detalhes da issue:

```bash
gh issue view <número>
```

Use o título, a descrição e os comentários para guiar a implementação.

## Criar Pull Request

```bash
gh pr create --base develop --title "título" --body "$(cat <<'EOF'
## Resumo
- ...

## Plano de testes
- [ ] ...

<agente>-session: <id-da-sessao>
source: <owner>/<repositorio-da-sessao>
EOF
)"
```

A PR tem a `develop` como base (`--base develop`) e termina com o trailer da
sessão do agente e o repositório de origem da sessão (ver abaixo).

## Trailer com a sessão do agente

O final do corpo da PR **e da issue** contém, como trailer, a sessão do agente
que a gerou, separada do texto por uma linha em branco, no padrão
`<agente>-session: <id>`, com `<agente>` em minúsculas, seguida da linha
`source:` (ver abaixo), que é a última linha do corpo.

Exemplos de prefixo: `claude-session`, `codex-session`, `opencode-session`.

Exemplo de corpo de PR:

```text
## Resumo
- adiciona geração de relatório

## Plano de testes
- [x] npm test

claude-session: 2467180b-b4fd-4294-be5f-41e9cbc3c40a
source: <owner>/meu-repositorio
```

### Repositório de origem da sessão

A issue ou a PR pode ser criada em um repositório diferente daquele em que a
sessão roda (ex.: uma issue do `uduu-orders` aberta a partir de uma sessão no
`uduu`). Como o agente grava a sessão vinculada ao diretório em que ela roda, o
trailer traz também a linha `source:` com o repositório **da sessão** (não o da
issue ou da PR), logo após a linha `<agente>-session:`:

```text
## Contexto
- ...

claude-session: f7703778-90ea-4a1c-8160-c923ece479f9
source: <owner>/uduu
```

-   `source` usa o formato `<owner>/<repositorio>` do GitHub, obtido no
    diretório de trabalho da sessão com
    `gh repo view --json nameWithOwner -q .nameWithOwner`.
-   Se o diretório da sessão não for um repositório GitHub, use o caminho
    absoluto desse diretório.
-   Inclua `source` mesmo quando a issue ou a PR é criada no próprio
    repositório da sessão.

Regras:

-   O prefixo identifica o agente que gerou a PR ou a issue, indicando qual
    ferramenta usar para recuperar a sessão.
-   Use o ID real da sessão em andamento; nunca invente nem deixe placeholder.
-   No Claude Code, o ID é o nome do arquivo `.jsonl` mais recente da sessão em
    `~/.claude/projects/<diretorio-da-worktree>/` (permite retomar com
    `claude --resume <id>`). Em outros agentes, use o identificador de sessão
    equivalente.
-   Se não for possível determinar o ID, informe isso ao usuário em vez de
    omitir silenciosamente.
