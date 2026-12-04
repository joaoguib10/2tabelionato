#!/usr/bin/env bash
# PostToolUse: formata e verifica o arquivo Python do backend recém-editado.
# Saída 2 devolve os erros restantes ao Claude para correção.
set -uo pipefail

raiz="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}"
venv="$raiz/backend/.venv/bin"
arquivo=$(jq -r '.tool_input.file_path // empty')

case "$arquivo" in
  "$raiz"/backend/*.py) ;;
  *) exit 0 ;;
esac
[ -f "$arquivo" ] || exit 0
case "$arquivo" in "$raiz"/backend/.venv/*) exit 0 ;; esac

cd "$raiz"
"$venv/ruff" check --fix --quiet "$arquivo" >/dev/null 2>&1
"$venv/black" --quiet "$arquivo" >/dev/null 2>&1

if ! saida=$("$venv/ruff" check "$arquivo" 2>&1); then
  echo "ruff encontrou problemas em $arquivo que não são corrigíveis automaticamente:" >&2
  echo "$saida" >&2
  exit 2
fi
exit 0
