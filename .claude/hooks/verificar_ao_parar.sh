#!/usr/bin/env bash
# Stop: antes de o Claude concluir, verifica os arquivos Python alterados do backend
# (ruff, black, import-linter e testes dos módulos afetados). Saída 2 bloqueia a
# conclusão e devolve os erros. Na segunda tentativa seguida não bloqueia, para não
# prender a sessão em laço; o problema continua listado no relatório.
set -uo pipefail

entrada=$(cat)
raiz="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}"
venv="$raiz/backend/.venv/bin"
cd "$raiz/backend" || exit 0

alterados=()
while IFS= read -r caminho; do
  [ -f "$raiz/$caminho" ] && alterados+=("$raiz/$caminho")
done < <(git -C "$raiz" status --porcelain --untracked-files=all -- backend \
  | awk '{print $NF}' | grep -E '\.py$' | grep -v '^backend/\.venv/')

[ ${#alterados[@]} -eq 0 ] && exit 0

falhas=""

if ! saida=$("$venv/ruff" check "${alterados[@]}" 2>&1); then
  falhas+=$'\n## ruff\n'"$saida"
fi
if ! saida=$("$venv/black" --check --quiet "${alterados[@]}" 2>&1); then
  falhas+=$'\n## black\n'"$saida"
fi
if ! saida=$("$venv/lint-imports" --config ../pyproject.toml 2>&1); then
  falhas+=$'\n## import-linter (regra de dependência)\n'"$(echo "$saida" | grep -vE '^[[:space:]]*$' | tail -30)"
fi

# Tipos: confere que as implementações cumprem as portas (só código novo).
if printf '%s\n' "${alterados[@]}" | grep -qE '/backend/app/(consulta|shared)/'; then
  if ! saida=$("$venv/pyright" -p ../pyproject.toml 2>&1); then
    falhas+=$'\n## pyright (tipos e contratos das portas)\n'"$(echo "$saida" | grep -E 'error|warning' | tail -20)"
  fi
fi

# Testes: arquivos de teste alterados + tests/<modulo>/ de cada módulo novo alterado.
alvos=()
for arquivo in "${alterados[@]}"; do
  relativo="${arquivo#"$raiz"/backend/}"
  case "$relativo" in
    tests/*.py) alvos+=("$relativo") ;;
    app/*/*/*.py | app/*/*/*/*.py)
      modulo=$(echo "$relativo" | cut -d/ -f2)
      [ -d "tests/$modulo" ] && alvos+=("tests/$modulo")
      ;;
  esac
done
if [ ${#alvos[@]} -gt 0 ]; then
  unicos=$(printf '%s\n' "${alvos[@]}" | sort -u)
  # shellcheck disable=SC2086
  if ! saida=$("$venv/pytest" -q -p no:cacheprovider $unicos 2>&1); then
    falhas+=$'\n## pytest '"$(echo $unicos)"$'\n'"$(echo "$saida" | tail -40)"
  fi
fi

[ -z "$falhas" ] && exit 0

if [ "$(echo "$entrada" | jq -r '.stop_hook_active // false')" = "true" ]; then
  exit 0
fi
{
  echo "Verificações do backend falharam nos arquivos alterados. Corrija antes de concluir"
  echo "(falhas legadas conhecidas estão em docs/arquitetura/BACKEND_TESTES.md):"
  echo "$falhas"
} >&2
exit 2
