# Backend

Siga [docs/arquitetura/BACKEND_CAMADAS.md](../docs/arquitetura/BACKEND_CAMADAS.md) e [docs/arquitetura/BACKEND_TESTES.md](../docs/arquitetura/BACKEND_TESTES.md). Resumo do que mais importa ao escrever código:

- Código novo vai em `app/<modulo>/{domain,application,infrastructure,api}`; nunca em `app/routers/` ou `app/services/`, que são legado em migração.
- Controller só faz HTTP e chama um caso de uso. Caso de uso não importa FastAPI, SQLAlchemy, `app.models`, `app.config` nem SDKs; fala com o mundo por portas (`Protocol`) em `application/ports.py`, e cada implementação declara a porta que cumpre (`class X(Porta)`).
- Código novo não importa lógica antiga (`app.routers`, `app.services`, `app.prompts`, `app.schemas`...): recrie em arquivos novos do módulo. Da base existente, só `app.models`, `app.database`, `app.dependencies.get_db`, `app.auth` e `app.config`.
- Erros de negócio herdam de `app.shared.erros.ErroDominio`; nunca `HTTPException` fora de `api/`.
- Testes de caso de uso usam fakes das portas; não usar `monkeypatch` em módulos para trocar dependências.
- Migre **uma rota por vez** e **não altere o código legado** (routers, services, `main.py`, testes antigos): escreva a versão nova ao lado, com mesmo prefixo, rotas e schemas, e testes próprios em `tests/<modulo>/`. Registrar o router novo em `main.py` e remover o legado só com aprovação explícita do usuário.

## Antes de concluir uma tarefa

```bash
.venv/bin/ruff check . && .venv/bin/black --check .
.venv/bin/lint-imports --config ../pyproject.toml
.venv/bin/pyright -p ../pyproject.toml
.venv/bin/pytest tests/<modulo>        # e a suíte completa ao migrar rotas
```

O hook de parada (`.claude/hooks/verificar_ao_parar.sh`) roda essas verificações nos módulos alterados e bloqueia a conclusão se falharem. A suíte legada tem falhas conhecidas listadas em `BACKEND_TESTES.md`; não as atribua ao seu trabalho, mas também não as aumente.

## Armadilhas do projeto

- `conftest.py` usa SQLite: SQL específico de Postgres (pgvector, `to_tsvector`) precisa ficar atrás de porta.
- `consultar_stream` executa a consulta em thread com `SessionLocal` próprio; casos de uso não podem depender da `Session` da requisição implicitamente.
- Prompts da Consulta nova ficam em `app/consulta/domain/servicos/prompts.py`; os do legado, em `app/prompts/`. Mudar texto de prompt muda o comportamento da IA.
- Estado e pendências do módulo migrado: [docs/arquitetura/CONSULTA_MODULO.md](../docs/arquitetura/CONSULTA_MODULO.md).
