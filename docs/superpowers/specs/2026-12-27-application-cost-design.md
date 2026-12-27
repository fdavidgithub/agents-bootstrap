# Custo da aplicação — design

## Intenção

Ao pedir "atualize o custo da aplicação", o agente coleta os tokens usados nas
sessões do Claude Code e do OpenCode daquele repositório, acumula em CSV e
regera `docs/application/cost.md`, como já ocorre com `health.md`.

O histórico precisa sobreviver à limpeza dos transcripts do Claude (o mais
antigo na máquina tem cerca de 30 dias).

## Objetivos

- Histórico versionado junto do projeto, em texto.
- Rodar de novo não duplica nem reduz o que já foi registrado.
- Incluir subagentes e worktrees, inclusive as já removidas.

## Fora do escopo

- Codex, Grok e Kilo.
- Recuperar sessões apagadas antes da primeira coleta.
- Valor pago em assinatura: o custo do Claude é o equivalente a preço de API.
- Guardar conteúdo de conversas ou caminhos locais.

## Abordagens

1. **CSV em `docs/application/` (escolhida pelo usuário).** Acompanha o
   projeto, tem diff legível e merge possível.
2. **SQLite no repositório.** Consulta direta, mas binário: conflita sem merge.
3. **SQLite único por máquina.** Sem conflito, mas não acompanha o projeto.
4. **JSONL.** Aceita campos variáveis, mas é pior de ler e as colunas aqui são
   fixas.

## Arquivos

Na skill, distribuída aos projetos pelo sync:

- `shared/skills/application-cost/SKILL.md` — quando usar, comando, limitações.
- `shared/skills/application-cost/scripts/update_cost.py` — coleta e relatório.
- `shared/skills/application-cost/prices.csv` — `modelo, tarifa, vigente_desde,
  input, output, cache_write_5m, cache_write_1h, cache_read, fonte,
  consultado_em` (USD por 1M). `vigente_desde` (AAAA-MM) vazio vale desde o
  lançamento.

No projeto analisado:

- `docs/application/cost_usage.csv` — dados acumulados (tabela de uso).
- `docs/application/cost.md` — relatório, sobrescrito por completo.

### `cost_usage.csv`

Uma linha por `ferramenta + sessao + modelo + mes + tarifa` (chave):

`ferramenta, sessao, modelo, mes, tarifa, mensagens, input, output, reasoning,
cache_write_5m, cache_write_1h, cache_read, custo_usd`

- `custo_usd` só é preenchido para o OpenCode, que já registra o próprio custo.
  O do Claude é calculado no relatório, então corrigir um preço corrige o
  passado.
- `tarifa` é `padrao`, `longa` (prompt acima de 100 mil tokens, contando cache)
  ou `rapida` (modo rápido). O Haiku 5.5 cobra 5× mais na `longa`, e isso só dá
  para saber mensagem a mensagem. Modelo sem preço próprio para `longa` usa o
  `padrao`; sem preço para `rapida`, aparece como "sem preço".
- `mes` em UTC, para não variar entre máquinas.
- Linhas ordenadas pela chave, para diffs pequenos.
- Leitura pelo nome da coluna; coluna ausente vale vazio, para aceitar arquivos
  antigos.
- Números validados ao ler: linha corrompida interrompe com erro e não altera
  nenhum arquivo.

## Comportamento

1. **Identificar as sessões** pelo diretório em que rodaram: raiz do repositório
   e subpastas (inclui `.worktrees/`), worktrees listadas pelo Git e os caminhos
   `~/orca/workspaces/<repo>/` e `~/.herdr/worktrees/<repo>/`, que cobrem
   worktrees já removidas. A mesma regra vale para as duas ferramentas.
2. **Claude:** ler os `.jsonl` das sessões e dos subagentes, deduplicando por
   `message.id`. Ignorar o modelo `<synthetic>`.
3. **OpenCode:** ler as mensagens em `opencode.db`, aberto só para leitura.
4. **Mesclar:** linha nova entra; linha existente só é trocada se a coleta tiver
   tantas ou mais mensagens. Nada é removido quando some na origem.
5. **Relatório:** data e comando, total, custo por mês, por ferramenta e por
   modelo, preços aplicados e limitações. Modelo sem preço aparece como "sem
   preço", com seus tokens, e fica fora do total com aviso explícito.

Se uma ferramenta não estiver instalada, avisar e seguir com a outra. Se o
OpenCode ou um transcript não puder ser lido, informar no terminal e no
relatório, para uma coleta parcial não parecer completa.

**Conflito de merge no CSV:** manter as linhas dos dois lados e rodar de novo;
chaves repetidas são unificadas pela linha com mais mensagens.

## Restrição do usuário

- **Python 3 só com biblioteca padrão:** nenhum pacote a instalar, nenhum venv.

## Decisões do agente

- **Uma linha por sessão/modelo/mês**, não por mensagem: 262 linhas em vez de
  11.548 no maior projeto medido. Nenhuma mensagem se repete entre sessões hoje.
- **Preços na skill**, não em cada projeto: atualiza-se em um lugar só.

## Mudanças em arquivos existentes

- Manter `scripts/cost_claude.sh` e `scripts/cost_opencode.sh` como estão, para
  consulta rápida e conferência.
- Remover `shared/application_cost.md`, exemplo antigo com cálculo de cache de
  5 min.
- Citar a skill e os dois arquivos no `README.md` e no `shared/AGENTS.md`.

## Verificação

- Testes com transcripts e banco fictícios: deduplicação, subagentes, worktree
  removida, cache 5m/1h, segunda execução sem mudança, origem apagada,
  chave repetida no CSV e modelo sem preço.
- Execução real neste repositório, comparada com o `cost_claude.sh` atual e com
  o `opencode stats`.
