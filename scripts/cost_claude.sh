#!/usr/bin/env bash
# Soma os tokens de uso (input/output/cache) de uma sessao do Claude Code
# a partir do arquivo .jsonl da sessao, agrupando por modelo usado.
# Nao depende de jq.
#
# IMPORTANTE: uma resposta da API com varios blocos de conteudo (thinking,
# texto, tool_use...) e gravada em VARIAS linhas do jsonl, cada uma repetindo
# o mesmo objeto "usage" (e o mesmo "model") da resposta inteira. Por isso
# deduplicamos por message.id (msg_...) antes de somar, senao os tokens sao
# contados 2x/3x.
set -euo pipefail

FILE="${1:?Uso: $0 /caminho/para/sessao.jsonl}"

awk '
  {
    id = ""
    if (match($0, /"id":"msg_[A-Za-z0-9]+"/)) {
      id = substr($0, RSTART, RLENGTH)
    }
    # so processa linhas de resposta do assistente (tem id de mensagem + usage)
    if (id == "" || (id in seen) || $0 !~ /"usage":\{/) next
    seen[id] = 1

    model = "desconhecido"
    if (match($0, /"model":"[^"]+"/)) {
      m = substr($0, RSTART, RLENGTH)
      split(m, mp, "\""); model = mp[4]
    }

    in_t = 0; out_t = 0; cc_t = 0; cr_t = 0
    if (match($0, /"input_tokens":[0-9]+/)) {
      split(substr($0, RSTART, RLENGTH), a, ":"); in_t = a[2]
    }
    if (match($0, /"output_tokens":[0-9]+/)) {
      split(substr($0, RSTART, RLENGTH), a, ":"); out_t = a[2]
    }
    if (match($0, /"cache_creation_input_tokens":[0-9]+/)) {
      split(substr($0, RSTART, RLENGTH), a, ":"); cc_t = a[2]
    }
    if (match($0, /"cache_read_input_tokens":[0-9]+/)) {
      split(substr($0, RSTART, RLENGTH), a, ":"); cr_t = a[2]
    }

    sum_in[model]  += in_t
    sum_out[model] += out_t
    sum_cc[model]  += cc_t
    sum_cr[model]  += cr_t
    msgs[model]++

    total_in  += in_t
    total_out += out_t
    total_cc  += cc_t
    total_cr  += cr_t
    total_msgs++

    models[model] = 1
  }
  END {
    for (m in models) {
      printf "model=%s\n", m
      printf "  mensagens_unicas=%d\n", msgs[m]
      printf "  input=%d\n", sum_in[m]
      printf "  output=%d\n", sum_out[m]
      printf "  cache_creation=%d\n", sum_cc[m]
      printf "  cache_read=%d\n", sum_cr[m]
    }
    printf "TOTAL\n"
    printf "  mensagens_unicas=%d\n", total_msgs
    printf "  input=%d\n", total_in
    printf "  output=%d\n", total_out
    printf "  cache_creation=%d\n", total_cc
    printf "  cache_read=%d\n", total_cr
  }
' "$FILE"
