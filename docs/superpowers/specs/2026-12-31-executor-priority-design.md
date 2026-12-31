# Prioridade de executores nos pipelines

Data: 2026-12-31. Status: aprovado pelo usuário.

## Objetivo

Quando o agente que implementa está indisponível ou sem limite, o orquestrador
passa automaticamente para o próximo de uma lista. A lista fica fora dos
prompts, porque sempre surgem agentes novos.

## Arquivo

- Caminho: `.agents-bootstrap/executors`, no diretório principal do projeto.
- Local e opcional: não é versionado (a pasta já está no `.gitignore`), não é
  distribuído pelo sync e é criado pelo usuário, a partir de
  `.agents-bootstrap/executors.example` (origem: `shared/executors.example`).
- Uma linha `agente@modelo` por executor, em ordem de prioridade. Linhas vazias
  e iniciadas por `#` são ignoradas. O nome do agente não diferencia maiúsculas
  de minúsculas. O modelo é tudo o que vem depois do primeiro `@`.
- É lido sempre do diretório principal: arquivos ignorados pelo git não
  aparecem em worktrees novas.
- Sem o arquivo, vale o comportamento atual: somente OpenCode com
  `opencode-go/deepseek-v4-pro`; se não estiver disponível, parar e avisar.
- Arquivo existente, mas sem linha válida ou com linha malformada: parar e
  avisar (decisão do autor do design).

## Comportamento

1. Antes de cada disparo, conferir se o agente e o modelo existem. Se não,
   registrar o motivo e ir para a próxima linha.
2. Se o executor parar por limite, crédito ou cota, guardar a mensagem como
   evidência, encerrar o worker e confirmar que parou antes de iniciar outro.
   Sem essa confirmação, parar e avisar.
3. O próximo recebe o mesmo prompt e um aviso de continuação: conferir commits
   e alterações pendentes, preservar o que está feito e seguir dali, na mesma
   worktree e branch.
4. Teste falhando, plano bloqueado, pedido de permissão ou causa incerta não
   provocam troca: parar e avisar.
5. Cada linha é tentada uma vez por issue. Lista esgotada: parar e avisar com o
   motivo de cada linha.
6. O relatório final informa quem implementou e cada troca.

## Restrições

- No Orca, um agente novo só exige a linha no arquivo, desde que o Orca suporte
  o agente e a escolha de modelo. No herdr, exige também cadastrar o comando.
- O Orca não informa falta de limite de forma específica: ela é reconhecida
  pela saída do worker.
- O OpenCode sem limite não encerra nem mostra o erro (verificado em
  2026-12-31): a mensagem só vai para o log. No Orca, um vigia do log acorda o
  orquestrador; no herdr, `--print-logs` leva o erro à tela.
- O Orca interrompe uma cadeia `--retry-of` depois de três disparos que
  falham. Essa proteção não é contornada: o pipeline para e avisa.

## Abordagens

- **Instruções nas duas skills (escolhida):** o orquestrador já lê a saída do
  worker e interpreta as mensagens de limite.
- **Script de troca automática:** mais previsível, mas dependeria do texto de
  erro de cada CLI, que muda entre versões.

## Arquivos alterados

- `shared/skills/orca-pipeline/SKILL.md` e `shared/skills/herdr-pipeline/SKILL.md`
- `shared/AGENTS.md`: a regra do modelo fixo passa a apontar para a lista
- `README.md`: documenta o arquivo

O bloco `ENTREGA OPENCODE` passa a se chamar `ENTREGA EXECUTOR`.

## Fora do escopo

Mudar os modelos das demais etapas, consultar saldo antes do disparo e criar o
arquivo automaticamente.
