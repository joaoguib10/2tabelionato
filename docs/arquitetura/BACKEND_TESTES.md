# Testes do backend

Complementa [BACKEND_CAMADAS.md](BACKEND_CAMADAS.md). Cada camada tem um tipo de teste; nenhum teste depende de Ollama, Gemini, OCR ou Whisper reais.

## Onde ficam

```
backend/tests/
  conftest.py                  fixtures compartilhadas (SQLite em memória, client, tokens)
  <modulo>/
    domain/                    testes unitários puros
    application/               casos de uso com fakes
    infrastructure/            repositories contra o SQLite; gateways com SDK falso
      conftest.py              dados fictícios do módulo (ex.: acervo liberado)
    api/                       rotas via TestClient
      conftest.py              app de teste só com o router novo (enquanto não está em main.py)
    fakes.py                   implementações em memória das portas do módulo
  test_*.py                    suíte legada (mantida até o módulo ser migrado)
```

A suíte roda em **SQLite em memória** (`conftest.py`); não precisa de Postgres. Recursos específicos do Postgres (pgvector, índice de texto completo) ficam atrás de portas e são testados pelo comportamento do adaptador, com marcação `@pytest.mark.postgres` quando exigirem o banco real.

## Por camada

| Camada | Como testar | Proibido |
|---|---|---|
| **Domínio** | Chamar funções e métodos diretamente com valores construídos no teste. Um teste por regra/exceção. | Banco, `TestClient`, `monkeypatch`. |
| **Caso de uso** | Instanciar o caso de uso com os **fakes** de `fakes.py` (`HistoricoEmMemoria`, `ProvedorFalso`, `BuscaFixa`...) e conferir saída e efeitos nos fakes. | Banco real; patch de módulo. |
| **Repository / gateway** | Repository contra o SQLite da fixture; gateway com o cliente HTTP/SDK substituído por um dublê na fronteira, injetado pelo construtor (ex.: `GeminiConsulta(..., fabrica_cliente=lambda _c: cliente_falso)`). | Chamar o serviço externo de verdade. |
| **API** | `TestClient` + `app.dependency_overrides` para trocar o caso de uso ou as portas. Confere rota, status, schema e permissão. Enquanto o router novo não estiver em `main.py`, usa o app de teste do `api/conftest.py`. | Reimplementar regra de negócio no teste; usar rotas legadas para conferir o resultado (leia as tabelas). |

## Regras

- **Não usar `monkeypatch.setattr` em módulo de router ou de caso de uso** para trocar dependências. Substitua pela porta (construtor ou `dependency_overrides`). `monkeypatch` continua aceitável para variáveis de ambiente e diretórios temporários.
- Fakes são classes simples e explícitas, uma por porta, reutilizadas entre os testes do módulo.
- Nomes de teste descrevem o comportamento em português: `test_consulta_sem_fonte_registra_base_insuficiente`.
- Ao migrar código legado, os testes legados que cobrem aquele comportamento são **reescritos** na estrutura nova antes de o código legado ser removido. Cobertura não pode diminuir.
- Dados de teste são fictícios. Nunca use documentos, nomes ou CPFs reais.
- Testes do módulo novo **não importam código legado**. Comparações com o legado são feitas fora do repositório (ver abaixo).

## Comandos

```bash
cd backend
.venv/bin/pytest                         # suíte completa (~1 min)
.venv/bin/pytest tests/consulta          # um módulo
.venv/bin/lint-imports --config ../pyproject.toml   # regra de dependência
.venv/bin/pyright -p ../pyproject.toml              # tipos e contratos das portas (código novo)
.venv/bin/ruff check . && .venv/bin/black --check .
```

## Verificação ao migrar código legado

Como o comportamento não pode mudar, cada migração passa por quatro conferências:

1. **Identidade da cópia:** a definição copiada é comparada por AST com a original, renomeando só os nomes previstos. Qualquer diferença de lógica aparece.
2. **Equivalência em execução:** um script fora do repositório roda legado e novo com as mesmas entradas, o mesmo banco SQLite e o mesmo dublê do provedor, e compara resultados e argumentos enviados ao provedor. Confira também que os dados exercitam caminhos não vazios.
3. **Contrato da API:** o `openapi.json` gerado com o router novo é comparado com o do legado.
4. **Suíte completa:** nenhuma falha nova em relação à linha de base abaixo.

O lint (`ruff`) ainda é necessário depois da comparação por AST: ela não detecta, por exemplo, uma função renomeada que passou a colidir com uma variável local.

## Integração contínua (GitHub Actions)

O workflow `.github/workflows/ci.yml` roda em todo push e pull request, no job **Backend**:

1. Instala `requirements.txt`, as ferramentas do `requirements-dev.txt` e o `rarfile`. O `openai-whisper` (e o PyTorch) fica de fora: só é importado dentro das funções da Ata, e a suíte dá o mesmo resultado sem ele.
2. `ruff` e `black` no código novo (`app/consulta`, `app/shared`, `tests/consulta`).
3. `lint-imports` (contratos de arquitetura) e `pyright` (tipos e portas).
4. `pytest tests/consulta`: precisa passar inteiro.
5. Suíte completa: reprova **só se aparecer falha nova**. As falhas anteriores à refatoração estão em `backend/tests/falhas_conhecidas.txt`, comparadas pelo script `.github/scripts/comparar_falhas.py`. Quando uma delas passar a funcionar, a CI avisa; remova a linha do arquivo.

O relatório JUnit da execução fica disponível como artefato `relatorio-testes` por 14 dias.

## Estado da linha de base (2026-11-25, `7bbf127`)

34 testes legados falham antes de qualquer refatoração (lista exata em `backend/tests/falhas_conhecidas.txt`):

| Arquivo | Falhas |
|---|---|
| `test_case_chat_flow.py` | 14 |
| `test_analysis_a2_assisted.py` | 5 |
| `test_consultation_knowledge_priority.py` | 4 |
| `test_external_ai_gateway.py` | 4 |
| `test_analysis_a1_tab.py`, `test_analysis_end_to_end.py`, `test_analysis_pre_a2.py`, `test_analysis_purchase_sale.py`, `test_consultation.py`, `test_migrations.py`, `test_prompts.py` | 1 cada |

Nos testes da Consulta, a causa principal é a mudança para Gemini exclusivo (`c368c81` em diante): os testes ainda simulam Ollama e busca local por `monkeypatch` em nomes que não existem mais no router. As falhas da Análise surgiram com os commits posteriores de fluxo de casos e ainda não foram diagnosticadas. A refatoração de cada módulo deve resolver as falhas dele reescrevendo os testes conforme este documento; atualize esta seção sempre que o número mudar.
