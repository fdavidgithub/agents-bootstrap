# agents-bootstrap

Repositório de prompts, instruções e templates utilizados por agentes de IA. Distribui arquivos compartilhados e de configuração para outros repositórios Git via o comando `agents.sh`.

## O que é instalado

Ao inicializar um repositório com este bootstrap, são criados:

- `.agents-bootstrap/` — arquivos gerenciados (não versionados): `AGENTS.md`, `skills/`, `executors.example`
- `AGENTS.md` — symlink para `.agents-bootstrap/AGENTS.md` (não versionado)
- Pastas ocultas de configuração (`.claude/`, `.codex/`, `.grok/`, `.kilo/`, `.cursor/`), copiadas de `config/<tool>/` — não versionadas
- Symlinks de skills apontando para `.agents-bootstrap/skills` — um por ferramenta: `.claude/skills`, `.agents/skills`, `.grok/skills`, `.kilo/skills` — não versionados
- `opencode.json` — copiado de `config/opencode/` para a **raiz** do projeto (não em `.opencode/`), pois é onde o opencode lê a config do projeto — não versionado
- `docs/guidelines/` — templates de documentação do projeto (versionados)
- `docs/application/version.md` — versão do projeto (Semantic Versioning) e histórico de incrementos MINOR/MAJOR, mantido pelo agente (versionado)
- Hook `post-merge` — executa `agents.sh sync` automaticamente após `git pull`

## Ferramentas suportadas

Todas leem o `AGENTS.md` da raiz. As skills vêm sempre de `shared/skills` (distribuídas em `.agents-bootstrap/skills`): `scripts/link_skills.sh` cria, para cada ferramenta, um symlink próprio para essa pasta. Nenhuma ferramenta depende da pasta de outra.

| Ferramenta  | Instruções | Link de skills (→ `.agents-bootstrap/skills`) | Config do projeto (origem → destino)                      |
| ----------- | ---------- | ----------------------------------------- | --------------------------------------------------------- |
| Claude Code | `CLAUDE.md` → `AGENTS.md` | `.claude/skills`               | `config/claude/` → `.claude/` (`settings.json`)           |
| OpenCode    | `AGENTS.md` | `.agents/skills`                         | `config/opencode/opencode.json` → `opencode.json`         |
| Codex       | `AGENTS.md` | `.agents/skills`                         | `config/codex/` → `.codex/` (`rules/default.rules`)       |
| Grok Build  | `AGENTS.md` | `.grok/skills`                           | `config/grok/` → `.grok/` (`config.toml`)                 |
| Kilo Code   | `AGENTS.md` | `.kilo/skills`                           | `config/kilo/` → `.kilo/` (`kilo.json`)                   |

As configs reproduzem a mesma política em cada ferramenta: bloquear `rm` e a leitura de `.env`/`.env.*`, e liberar explicitamente a leitura do `.envrc` para qualquer agente. Ressalvas:

- **Codex** só carrega `.codex/` (config e rules) em projetos marcados como confiáveis. Ele não tem regra para negar a leitura de arquivos, então ali só o `rm` fica bloqueado.
- **Grok** só carrega skills, instruções e regras de projeto (`.grok/config.toml` e `.claude/settings.json`) em pastas confiáveis: aceite o trust ao abrir o `grok` no projeto pela primeira vez, ou use `--trust` no modo headless. Confira o que foi carregado com `grok inspect`.
- **Grok e Kilo** também varrem `.agents/skills` (o Grok varre ainda `.claude/skills`). Como todos os links apontam para a mesma pasta, as skills se deduplicam pelo nome e prevalece a pasta da própria ferramenta (`.grok/skills`, `.kilo/skills`).
- **Kilo Code** também lê o `opencode.json` legado da raiz. As duas configs são mescladas, e com o mesmo conteúdo não há conflito.

## Instalação do comando `agents.sh`

Torne o script executável e disponível no PATH:

```bash
chmod +x /caminho/para/agents-bootstrap/agents.sh
ln -s /caminho/para/agents-bootstrap/agents.sh ~/.local/bin/agents.sh
```

## Configuração

Antes de usar, aponte o `agents.sh` para o diretório deste repositório:

```bash
agents.sh conf
```

O comando solicita o caminho absoluto do repositório `agents-bootstrap` e salva em `~/.config/agent-bootstrap/repo_path`.

## Uso

### Inicializar um novo repositório

Execute dentro do repositório Git que deseja configurar:

```bash
agents.sh init
```

Isso adiciona o remote `agents-bootstrap`, copia os arquivos compartilhados, cria o symlink `AGENTS.md` e instala o hook `post-merge`.

### Sincronizar atualizações

Para trazer as versões mais recentes dos arquivos compartilhados:

```bash
agents.sh sync
```

Os arquivos em `docs/guidelines/` e `docs/application/version.md` só são copiados se ainda não existirem (não sobrescreve personalizações).

As pastas de config (`config/<tool>/`) são copiadas para a raiz como pasta oculta (`.<tool>/`) — com a exceção de `config/opencode/`, cujos arquivos vão direto para a raiz do projeto (ex.: `opencode.json`), pois é ali que o opencode espera encontrar a config do projeto. Se o destino já existir e houver terminal, o sync pergunta antes de sobrescrever (`O` sobrescrever / `S` pular / `A` abortar). Em execuções não interativas (ex.: hook `post-merge`), pastas/arquivos existentes são sobrescritos sem perguntar.

### Verificar configuração atual

```bash
agents.sh conf
```

Exibe o repositório configurado e permite alterar o caminho.

## Saúde da aplicação (acoplamento)

A skill `shared/skills/application-health` mede o acoplamento aferente (`Ca`) e
eferente (`Ce`) dos arquivos e pastas de um projeto, sem nenhuma dependência
além de `bash` e `awk`. Os scripts ficam dentro da skill e rodam sobre o
diretório atual. Opções, leitura das métricas, limitações por linguagem e o
relatório a produzir em `docs/application/health.md` estão no `SKILL.md`.

## Custo da aplicação (tokens)

A skill `shared/skills/application-cost` soma os tokens das sessões do Claude
Code e do OpenCode de um projeto, incluindo subagentes e worktrees, e estima o
custo. O histórico se acumula em `docs/application/cost_usage.csv`, e o
relatório `docs/application/cost.md` é gerado a partir dele. Usa só `python3`,
sem pacotes a instalar. Preços, regras do histórico e limitações estão no
`SKILL.md`.

Os testes rodam com `python3 -m unittest discover -s tests`.

## Prioridade dos executores

As skills `orca-pipeline` e `herdr-pipeline` escolhem quem implementa pelo
arquivo `.agents-bootstrap/executors`, no diretório principal do projeto: uma
linha `agente@modelo` por executor, da maior para a menor prioridade. Para
criá-lo, copie o exemplo distribuído pelo sync e ajuste a lista:

```bash
cp .agents-bootstrap/executors.example .agents-bootstrap/executors
```

- O arquivo é local: a pasta está no `.gitignore`, e o sync não o cria nem o altera.
- Sem o arquivo, a implementação é só do OpenCode com `opencode-go/deepseek-v4-pro`.
- Se o executor estiver indisponível ou sem limite, o pipeline o encerra e
  continua com o próximo, na mesma worktree. Em outros bloqueios, para e avisa.
- Agente novo: no Orca, basta a linha, se o Orca suportar o agente e a escolha
  de modelo. No herdr, é preciso também acrescentar o comando dele à tabela da
  skill `herdr-pipeline`.
- No herdr, Grok, Codex e Claude rodam sem pedir aprovação, e o Codex, sem sandbox.

## Estrutura do repositório

| Pasta            | Papel                                                                        |
| ---------------- | ---------------------------------------------------------------------------- |
| `shared/`        | Arquivos distribuídos para `.agents-bootstrap/` nos projetos inicializados    |
| `scripts/`       | Scripts executados a partir deste repositório, não distribuídos               |
| `config/`        | Configurações por ferramenta, copiadas para a raiz do projeto                 |
| `templates/`     | Templates de `docs/`, copiados apenas se ainda não existirem                  |
| `tests/`         | Testes dos scripts das skills, não distribuídos                               |

## Fluxo recomendado

### Novo repositório

```bash
# 1. Configurar (uma única vez por máquina)
agents.sh conf

# 2. Inicializar o repositório alvo
cd /caminho/do/seu/projeto
agents.sh init
```

### Atualizações futuras

```bash
agents.sh sync
```

Após `git pull` em repositórios inicializados, o sync ocorre automaticamente via hook.

## Resumo dos comandos

| Comando          | Ação                                           |
| ---------------- | ---------------------------------------------- |
| `agents.sh conf` | Configura (ou exibe) o caminho do repositório  |
| `agents.sh init` | Inicializa um repositório Git com o bootstrap  |
| `agents.sh sync` | Sincroniza os arquivos compartilhados          |
