# Módulo Consulta (`app/consulta`)

Como ficou a primeira migração para a arquitetura de [BACKEND_CAMADAS.md](BACKEND_CAMADAS.md). Este documento descreve o estado atual; as regras gerais continuam naquele arquivo.

## Situação

| Item | Estado |
|---|---|
| Rotas migradas | `POST /api/consultar` e `POST /api/consultar/stream` (o stream só executa a mesma consulta em outra thread) |
| Em produção | **Não.** O router novo não está registrado em `main.py`; a rota ativa continua a legada em `app/routers/consultation.py` |
| Rotas ainda legadas | histórico, conversas (listar, obter, arquivar, excluir), excluir registro e feedback |
| Contrato da API | OpenAPI idêntico ao legado (verificado por comparação do `openapi.json`) |
| Testes | 86 em `backend/tests/consulta/`, sem importar código legado |

## Estrutura de pastas

```
app/
├── shared/                                 transversal a todos os módulos
│   ├── erros.py                            ErroDominio e subclasses (404, 409, 403, 401, 422, 503)
│   ├── http_erros.py                       registrar_tratamento_de_erros(app): ErroDominio → HTTP
│   ├── unidade_de_trabalho.py              porta UnidadeDeTrabalho (commit/rollback)
│   └── sqlalchemy_unidade_de_trabalho.py   implementação sobre a Session
│
└── consulta/
    ├── domain/                             regra pura: sem banco, HTTP, IA nem config
    │   ├── entidades.py                    Conversa
    │   ├── valores.py                      Fonte, SituacaoResposta, RespostaProvedor, MetadadosIA...
    │   ├── erros.py                        ConversaNaoEncontrada, ProvedorIndisponivel
    │   └── servicos/
    │       ├── privacidade.py              o que pode sair da VM (dados pessoais, caso concreto)
    │       ├── texto.py                    normalização, idioma, segmentação em afirmações
    │       ├── temas.py                    tema jurídico e tipo de pergunta
    │       ├── citacoes.py                 só exibe afirmação com apoio textual na fonte
    │       ├── checklist.py                conferência de respostas em lista
    │       ├── conversa.py                 histórico, esclarecimentos, consulta de recuperação
    │       ├── desfecho.py                 textos de resposta parcial/insuficiente, parâmetros (sem nome de IA fixo)
    │       ├── evidencias.py               trecho citado existe na versão local?
    │       ├── busca_textual.py            tokens, temas e artigos usados na busca
    │       └── prompts.py                  instruções de síntese (regras A1/A2/TAB, valem para qualquer IA)
    │
    ├── application/
    │   ├── ports.py                        interfaces (Protocol) que o caso de uso precisa
    │   ├── dtos.py                         RealizarConsultaEntrada/Saida, NovoRegistroConsulta
    │   └── use_cases/realizar_consulta.py  RealizarConsulta
    │
    ├── infrastructure/
    │   ├── ia/                             camada anticorrupção (ACL) dos provedores de IA
    │   │   └── gemini/
    │   │       ├── adaptador.py            GeminiConsulta: implementa as portas de IA
    │   │       ├── configuracao.py         ConfiguracaoGemini e descricao_gemini (nome, modelo, rótulos)
    │   │       ├── cliente.py              criação do cliente do SDK
    │   │       ├── prompts.py              prompt/instrução do File Search, thinking_level
    │   │       └── tradutor.py             JSON do Gemini → texto + CitacaoRemota
    │   └── repositories/
    │       ├── conversas.py                SqlAlchemyConversaRepository
    │       ├── historico.py                SqlAlchemyHistoricoConsultaRepository
    │       ├── busca_base_institucional.py SqlAlchemyBuscaBaseInstitucional + busca SQL
    │       ├── fontes_externas.py          validação local de citações (formato neutro: CitacaoRemota)
    │       ├── elegibilidade.py            quando um documento alimenta a Consulta
    │       └── sql_texto.py                expressões SQL de busca textual (iguais aos índices)
    │
    └── api/
        ├── controller.py                   rotas POST "" e "/stream"
        ├── schemas.py                      ConsultaRequest/Response (cópia exata do legado) + conversões
        └── dependencies.py                 composição: único ponto que conhece as classes concretas
```

## Dependências entre camadas

As setas apontam para quem é usado. Nenhuma seta sai do domínio.

```
                       ┌───────────────────────────────┐
   HTTP  ─────────────►│ api/controller.py             │
                       │ api/schemas.py                │
                       └───────┬───────────────┬───────┘
                               │ chama         │ monta (dependencies.py)
                               ▼               ▼
                       ┌────────────────┐   ┌──────────────────────────────┐
                       │ application    │   │ infrastructure               │
                       │ RealizarConsulta│◄──│ ia/gemini (ACL)              │
                       │ ports.py ◄──────┼───│ SqlAlchemy...Repository (x3) │
                       │ dtos.py        │ implementa                        │
                       └───────┬────────┘   └──────────────┬───────────────┘
                               │ usa                       │ usa
                               ▼                           ▼
                       ┌──────────────────────────────────────────────────┐
                       │ domain: entidades, valores, erros, servicos/      │
                       └──────────────────────────────────────────────────┘
```

O que cada camada pode usar fora do módulo (verificado pelo `import-linter`):

| Camada | Pode usar | Não pode usar |
|---|---|---|
| `domain`, `application` | só `app.consulta.domain`, `app.shared` e biblioteca padrão | FastAPI, SQLAlchemy, Pydantic, SDKs, `app.models`, `app.config`, qualquer legado |
| `infrastructure/ia/<provedor>` | SDK do provedor, portas, domínio, repositórios | lógica legada |
| `infrastructure/repositories` | `app.models` (tabelas), SQLAlchemy | SDK de IA, `infrastructure/ia`, lógica legada |
| `api` | FastAPI, Pydantic, `app.auth`, `app.database`, `app.dependencies.get_db`, `app.config` | lógica legada |

## Portas e implementações

Cada implementação declara a porta que cumpre (herda do `Protocol`), e o pyright confere a assinatura.

```
ports.py (application)                     implementação (infrastructure)
────────────────────────────────────────   ─────────────────────────────────────────
DisponibilidadeProvedor      ◄──────────┐
SintetizadorComEvidencias    ◄──────────┼── GeminiConsulta
ConsultaArquivosExterna      ◄──────────┘
BuscaBaseInstitucional       ◄───────────── SqlAlchemyBuscaBaseInstitucional
ConversaRepository           ◄───────────── SqlAlchemyConversaRepository
HistoricoConsultaRepository  ◄───────────── SqlAlchemyHistoricoConsultaRepository
UnidadeDeTrabalho (shared)   ◄───────────── SqlAlchemyUnidadeDeTrabalho (shared)
```

Sem porta, por decisão: a guarda de privacidade e a validação de citações são funções puras do domínio, chamadas diretamente; o `SqlAlchemyFontesExternas` é usado por dentro do adaptador (infraestrutura falando com infraestrutura), mas recebe citações já traduzidas (`CitacaoRemota`), sem conhecer o formato do Gemini.

## Camada anticorrupção da IA

O caso de uso fala só com portas neutras; tudo que é do Gemini fica em `infrastructure/ia/gemini/`.

```
 RealizarConsulta ──► portas neutras (ports.py) ◄──────────── implementa ──┐
     │                 SintetizadorComEvidencias                            │
     │                 ConsultaArquivosExterna                    infrastructure/ia/gemini/
     │                 DisponibilidadeProvedor                      adaptador.py ── usa ──► SDK google.genai
     │                                                              prompts.py   (File Search, thinking_level)
     └─ usa ──► ConfiguracaoConsulta.provedor: DescricaoProvedor ◄── configuracao.py (nome "Gemini", modelo, rótulos)
                (nome nas mensagens, modelo e rótulos do histórico)  tradutor.py  (JSON → CitacaoRemota)
                                                                            │
                                         repositories/fontes_externas ◄─────┘ valida citações neutras no banco

 api/dependencies.py: único lugar que escolhe a IA (instancia o adaptador e a descrição)
```

| Fica no domínio (vale para qualquer IA) | Fica na ACL do Gemini |
|---|---|
| Prompt e instrução de sistema da **síntese** (regras A1/A2/TAB) | Prompt e instrução de sistema do **File Search** |
| Montagem das evidências e limite de contexto | `thinking_level` (`minimal`/`low`/`medium`) e configuração da ferramenta |
| Mensagens ao usuário, com o nome do provedor como parâmetro | Nome exibido "Gemini", modelo, rótulos `Gemini API` / `Gemini File Search` |
| Validação de citações, idioma e escopo | Tradução do JSON de resposta (`steps`, `annotations`, `file_citation`) |

**Para trocar de IA:** criar `infrastructure/ia/<outra>/` implementando as três portas e uma função de descrição; trocar o adaptador e a descrição em `api/dependencies.py`. Domínio, caso de uso e os testes de ambos não mudam. Se a nova IA não tiver busca em arquivos gerenciada, o adaptador pode devolver `None` em `consultar` (a Consulta segue só com a síntese das evidências locais).

O `import-linter` garante a fronteira: domínio, aplicação e repositórios não podem importar `google` nem `app.consulta.infrastructure.ia`.

## Fluxo de uma consulta

```
controller          RealizarConsulta                         portas / domínio
    │  executar(entrada)  │                                          │
    │────────────────────►│ 1. obter ou criar a conversa ───────────►│ ConversaRepository
    │                     │    (arquivada é retomada)                │
    │                     │ 2. histórico da conversa ───────────────►│ HistoricoConsultaRepository
    │                     │ 3. guarda de privacidade ───────────────►│ domain/privacidade
    │                     │    dado pessoal? ─► grava recusa e para  │
    │                     │ 4. Gemini disponível? ──────────────────►│ DisponibilidadeProvedor
    │                     │    não ─► grava indisponível e para      │
    │                     │ 5. esclarecimento pendente? ────────────►│ domain/conversa
    │                     │ 6. busca local de trechos liberados ────►│ BuscaBaseInstitucional
    │                     │ 7. achou trechos? ─ sim ► síntese ──────►│ SintetizadorComEvidencias
    │                     │                    não ► File Search ───►│ ConsultaArquivosExterna
    │                     │    falha do provedor ─► "interrompida"   │
    │                     │ 8. idioma, esclarecimento e citações ───►│ domain/texto, citacoes, checklist
    │                     │ 9. grava histórico e fontes + commit ───►│ HistoricoConsultaRepository, UoW
    │◄────────────────────│ saída: SUFICIENTE / PARCIAL / INSUFICIENTE / ESCLARECIMENTO
```

A ordem das etapas 3 a 8 é uma decisão registrada em BACKEND_CAMADAS.md (seção 8): nada vai ao provedor antes da guarda de privacidade, e nada é exibido como confiável sem citação validada localmente.

## Relação com o código legado

- A regra que a Consulta usava do legado foi **recriada** dentro do módulo: `consultation.py` (funções de citação, checklist, temas, conversa), `external_ai_service.py` (privacidade, evidências, chamadas ao Gemini), `consultation_knowledge_service.py` (busca local), `document_eligibility.py`, `search_text.py`, `prompts/consulta.py` e os schemas da Consulta em `schemas.py`.
- Nada no legado foi alterado. As duas versões convivem até a aprovação da troca em `main.py`.
- Do `external_ai_service.py` só veio o caminho **institucional**: os ramos de casos da Análise ficaram de fora, então o módulo não acessa tabelas de casos.

### Como a cópia foi verificada

| Verificação | Resultado |
|---|---|
| Comparação de AST das definições copiadas (só nomes renomeados), feita antes dos ajustes abaixo | 99 definições idênticas ao original |
| Textos de instrução do Gemini comparados valor a valor | idênticos |
| Execução lado a lado, legado × novo, mesmo banco e mesmo cliente Gemini falso | 69 comparações iguais (resultado, argumentos enviados ao Gemini, fontes devolvidas) |
| OpenAPI das rotas | idêntico |
| Após a criação da ACL: mensagens e parâmetros do histórico com o Gemini comparados com os de antes; nova execução lado a lado com o legado | idênticos; 32 comparações com conteúdo não vazio |
| Suíte completa | nenhuma falha nova em relação à linha de base |

Ajustes feitos de propósito na cópia, sem mudar comportamento: itens duplicados removidos de um `set`, `encode("utf-8")` → `encode()`, dois `if` equivalentes combinados, `zip(..., strict=False)` explícito e anotações de tipo.

## Pendências conhecidas

| Pendência | Detalhe |
|---|---|
| Registrar o router novo em `main.py` | Depende de aprovação; junto, chamar `registrar_tratamento_de_erros(app)` e remover a rota legada |
| Migrar as rotas restantes do módulo | Histórico, conversas e feedback, uma por vez |
| `Fonte` ainda é `dict[str, Any]` | Trocar por `TypedDict` com as 17 chaves elimina a maior parte dos `Any`; o modo strict do pyright acusou 182 pontos sem tipo, a maioria por isso |
| Funções acima da complexidade 10 | `extrair_secoes_checklist`, `formatar_afirmacoes_parciais`, `garantir_citacoes`, `buscar_artigos_explicitos`, `buscar_documentos_institucionais_publicos`: copiadas sem alteração, marcadas com `noqa: C901` |
| Lacuna da guarda de privacidade | Nomes com partícula minúscula ("João da Silva") passam; comportamento herdado do legado e registrado em teste |
