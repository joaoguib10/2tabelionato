# Tabeleão

Aplicação local de apoio ao tabelionato: Consulta à base institucional, Análise documental por caso, Ata Notarial, Minutas, Revisões. Backend FastAPI + PostgreSQL/pgvector + Ollama local em `backend/`; frontend Next.js em `frontend/`. Visão funcional completa no [README.md](README.md).

## Regras inegociáveis

- **Privacidade.** Documentos e dados de casos da Análise nunca entram no acervo da Consulta nem são enviados a provedor externo. Nada sai da máquina fora das portas explícitas do gateway externo, que começa desligado.
- **Segredos.** Não ler, exibir nem versionar `.env`, chaves, tokens ou dados operacionais. Dados de teste são sempre fictícios.
- **IA é auxiliar.** Não remover validações de citação, de idioma ou de escopo para "melhorar" respostas: elas existem para a IA não atribuir à fonte o que a fonte não diz.
- **Contratos estáveis.** Refatorações não mudam rotas, schemas de API, códigos HTTP nem o banco, salvo pedido explícito.
- Não fazer `git push`, `alembic downgrade` nem apagar dados sem confirmação.

## Comandos

```bash
docker compose up -d                       # Postgres (desenvolvimento)
cd backend && source .venv/bin/activate
python -m alembic upgrade head
python -m uvicorn main:app --reload --port 8000   # Swagger em /docs
pytest                                      # testes (SQLite em memória)
cd frontend && npm run dev                  # interface em :3000
```

## Backend

As regras do backend estão em [backend/CLAUDE.md](backend/CLAUDE.md) e a especificação de arquitetura é obrigatória para código novo ou refatorado:

@docs/arquitetura/BACKEND_CAMADAS.md
@docs/arquitetura/BACKEND_TESTES.md
