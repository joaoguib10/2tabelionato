# Arquitetura do backend em camadas

Especificação obrigatória para todo código **novo ou refatorado** do backend. O código legado (`app/routers/`, `app/services/`, `app/models.py`, `app/schemas.py`) continua funcionando e será migrado módulo a módulo; ele não é modelo a seguir.

O objetivo é separar a **regra de negócio** (o que o tabelionato decide) do **detalhe técnico** (FastAPI, SQLAlchemy, Ollama, Gemini, OCR, Whisper), para que cada um possa mudar sem quebrar o outro e para que a regra seja testável sem banco nem IA.

## 1. Princípios

1. **Monólito modular por domínio.** Cada contexto do negócio é um pacote em `app/`: `consulta`, `acervo`, `analise`, `atas`, `minutas`, `revisoes`, `usuarios`. Um módulo não importa a camada interna de outro; usa a interface pública dele (o pacote `application` do outro módulo).
2. **Regra de dependência.** As dependências apontam para dentro: `api → infrastructure → application → domain`. O domínio não conhece ninguém.
3. **Portas e adaptadores só onde há algo externo.** Banco, IA, OCR, áudio, arquivos e relógio ficam atrás de uma interface (`Protocol`). Funções puras continuam funções.
4. **Profundidade proporcional à regra.** Módulos com regra rica (`consulta`, `analise`, `acervo`) usam as quatro camadas. Módulos de cadastro (`usuarios`) podem usar a variante simples (seção 6).
5. **Mesma API externa.** Refatorar não muda rota, método, schema de entrada/saída, código HTTP nem banco. O frontend não deve perceber a mudança.

## 2. Estrutura de um módulo

```
app/
  shared/                       transversal: erros de domínio, unidade de trabalho, handler HTTP de erros
  <modulo>/
    domain/                     regra de negócio pura
      entidades.py              entidades e agregados
      valores.py                value objects e enums
      servicos/                 domain services (regras entre entidades)
      erros.py                  erros de domínio do módulo
    application/                casos de uso
      ports.py                  interfaces (Protocol) que o módulo precisa
      dtos.py                   entrada e saída dos casos de uso
      use_cases/<acao>.py       um arquivo por caso de uso
    infrastructure/             detalhes técnicos
      repositories/             implementações SQLAlchemy das portas de dados
      ia/<provedor>/            camada anticorrupção (ACL) de cada provedor de IA
      gateways/                 adaptadores de outros serviços externos (OCR, Whisper...)
    api/                        borda HTTP
      controller.py             rotas FastAPI (APIRouter)
      schemas.py                modelos Pydantic de request/response
      dependencies.py           composição: monta os casos de uso com Depends
```

## 3. Responsabilidade de cada peça

| Peça | Faz | Nunca faz |
|---|---|---|
| **Controller** (`api/controller.py`) | Recebe HTTP, valida via schema Pydantic, checa autenticação/perfil, chama **um** caso de uso, converte o resultado em schema de resposta. Cuida de detalhes de transporte (SSE, upload, download, cabeçalhos). | Regra de negócio; acesso a `Session`; chamar gateway ou repository diretamente; decidir fallback entre fontes. |
| **Schema** (`api/schemas.py`) | Contrato HTTP em Pydantic. Converte de/para DTO (`from_dto`, `to_dto`). | Ser usado dentro de `application` ou `domain`. |
| **Caso de uso** (`application/use_cases/`) | Uma ação do sistema (`RealizarConsulta`, `ConcluirCaso`). Orquestra: busca dados pelas portas, aciona entidades e domain services, persiste, confirma a transação, registra log de métricas. | Importar FastAPI, SQLAlchemy, `app.models`, `app.config`, SDKs externos; conhecer código HTTP. |
| **DTO** (`application/dtos.py`) | `@dataclass(frozen=True)` com a entrada e a saída do caso de uso. | Ser Pydantic ou model SQLAlchemy. |
| **Entidade / agregado** (`domain/entidades.py`) | Dados com identidade e as regras que dependem só deles: transições de estado (`caso.concluir()`), invariantes. Lança erro de domínio quando a regra é violada. | I/O de qualquer tipo; ler configuração ou relógio global. |
| **Value object** (`domain/valores.py`) | Valor imutável sem identidade: `Fonte`, `Citacao`, `SituacaoResposta` (enum). | Ser mutável. |
| **Domain service** (`domain/servicos/`) | Regra que envolve várias entidades ou não pertence a nenhuma: validar citações, filtrar fontes por tema, montar contexto. Pode ser função pura ou classe sem estado. | I/O. |
| **Porta** (`application/ports.py`) | `typing.Protocol` descrevendo o que o caso de uso precisa: `HistoricoConsultaRepository`, `SintetizadorComEvidencias`, `BuscaBaseInstitucional`. Nomes no vocabulário do negócio. A implementação declara a porta herdando dela (`class SqlAlchemyConversaRepository(ConversaRepository)`). | Expor tipos de SQLAlchemy, httpx ou SDK nos parâmetros/retornos. |
| **Repository** (`infrastructure/repositories/`) | Implementa a porta de dados com SQLAlchemy; converte model ↔ entidade. Faz `add`/`flush`. | Regra de negócio; `commit` (é da unidade de trabalho). |
| **Gateway** (`infrastructure/gateways/`) | Implementa a porta de um serviço externo; traduz exceções técnicas em erros da porta (ex.: timeout → `ProvedorIndisponivel`). | Regra de negócio; decidir se a resposta é válida. |
| **ACL de IA** (`infrastructure/ia/<provedor>/`) | Gateway de um provedor de IA, isolado como camada anticorrupção: adaptador das portas, cliente do SDK, prompts e parâmetros próprios do provedor, tradução da resposta para tipos neutros e a `DescricaoProvedor` (nome, modelo, rótulos do histórico). | Ser importada por domínio, aplicação ou repositórios; espalhar nome ou formato do provedor fora da pasta. |
| **Composição** (`api/dependencies.py`) | Funções `Depends` que instanciam repositories/gateways com a `Session` e entregam o caso de uso pronto. Único lugar onde `app.config` é lido para o módulo. | Lógica. |

### Exemplo mínimo

```python
# domain/entidades.py
class Caso:
    def concluir(self, quando: datetime) -> None:
        if self.status is StatusCaso.CONCLUIDO:
            raise CasoJaConcluido(self.id)
        self.status = StatusCaso.CONCLUIDO
        self.concluido_em = quando

# application/ports.py
class CasoRepository(Protocol):
    def obter(self, caso_id: UUID) -> Caso | None: ...
    def salvar(self, caso: Caso) -> None: ...

# application/use_cases/concluir_caso.py
class ConcluirCaso:
    def __init__(self, casos: CasoRepository, uow: UnidadeDeTrabalho, relogio: Relogio):
        self._casos, self._uow, self._relogio = casos, uow, relogio

    def executar(self, entrada: ConcluirCasoEntrada) -> CasoSaida:
        caso = self._casos.obter(entrada.caso_id)
        if caso is None:
            raise CasoNaoEncontrado(entrada.caso_id)
        caso.concluir(self._relogio.agora())
        self._casos.salvar(caso)
        self._uow.commit()
        return CasoSaida.de(caso)

# api/controller.py
@router.post("/casos/{caso_id}/concluir", response_model=CasoResponse)
def concluir(caso_id: UUID, usuario=Depends(get_current_user),
             caso_de_uso: ConcluirCaso = Depends(concluir_caso)):
    saida = caso_de_uso.executar(ConcluirCasoEntrada(caso_id, usuario.id))
    return CasoResponse.from_dto(saida)
```

## 4. Regras transversais

- **Erros.** Todo erro de negócio herda de `app.shared.erros.ErroDominio` e tem subclasses semânticas (`RecursoNaoEncontrado`, `ConflitoDeEstado`, `AcessoNegado`, `NaoAutenticado`, `RegraViolada`, `ServicoExternoIndisponivel`). Um handler central, `app.shared.http_erros.registrar_tratamento_de_erros(app)`, converte para HTTP (404, 409, 403, 401, 422, 503); ele entra em `main.py` junto com o primeiro router novo aprovado. Casos de uso e domínio **nunca** lançam `HTTPException`.
- **Transação.** A porta `UnidadeDeTrabalho` (`commit`, `rollback`) vive em `app.shared`; a implementação SQLAlchemy envolve a `Session` da requisição. Só o caso de uso chama `commit`.
- **Tempo, ids e configuração.** Injetados. O domínio recebe `datetime`/limites como parâmetro; o caso de uso recebe `Relogio` e um objeto de configuração do módulo (dataclass) montado em `api/dependencies.py`.
- **Permissões.** Autenticação e perfil (`ADMIN`/`USUARIO`) são checados no controller com as dependências atuais (`get_current_user`, `require_roles`). Regra de acesso que depende do dado ("só o dono do caso ou ADMIN") é regra de negócio e fica no domínio/caso de uso.
- **Privacidade.** Dados de casos da Análise e da Ata nunca chegam às portas do acervo institucional nem a gateways externos. Toda saída para provedor externo passa por uma porta explícita, nunca por chamada direta, e só depois da guarda de privacidade do conteúdo enviado. Só fontes institucionais liberadas individualmente pelo ADMIN podem ser sincronizadas ou enviadas como evidência.
- **Logging.** `logging.getLogger(__name__)`. Sem conteúdo de documentos, perguntas, senhas ou tokens nos logs; registre ids, contagens e durações.
- **Tipos.** Tudo anotado; o pyright verifica `app/consulta` e `app/shared` (modo padrão) e roda no hook de parada. Sem `dict` solto atravessando camadas: use DTO, entidade ou value object. `Any` só onde o dado é de fato dinâmico (ex.: JSON devolvido pelo provedor). Pendente: `Fonte` ainda é `dict[str, Any]` (ver [CONSULTA_MODULO.md](CONSULTA_MODULO.md)).
- **Tamanho.** Funções com complexidade ciclomática até 10 (o ruff aplica). Caso de uso grande vira caso de uso + domain services ou estratégias.

## 5. Nomes

- Código e vocabulário de negócio em **português**, como no restante do projeto.
- Casos de uso: verbo no infinitivo em PascalCase, método `executar()` (`RealizarConsulta`, `AvaliarResposta`).
- Portas: substantivo do papel (`HistoricoRepository`, `GeradorResposta`, `BuscaEntendimentos`). Implementações: tecnologia + porta (`SqlAlchemyHistoricoRepository`, `OllamaGeradorResposta`).
- DTOs: `<CasoDeUso>Entrada` / `<CasoDeUso>Saida`.
- Erros: frase do problema (`CasoJaConcluido`, `ContextoCompletoExcedido`).

## 6. Variante simples (módulos de cadastro)

Quando não há regra além de validar e gravar:

```
app/usuarios/
  service.py        casos de uso como métodos de uma classe de serviço
  repository.py     porta (Protocol) + implementação SQLAlchemy
  controller.py
  schemas.py
  dependencies.py
```

Valem as mesmas proibições: o service não importa FastAPI nem lança `HTTPException`; o controller não acessa `Session`.

## 7. Convivência com o legado

- Código novo **não chama lógica legada**: nada de `app.routers`, `app.services`, `app.prompts`, `app.schemas`, `app.repositories`, `app.search_text` ou `app.permissions`. A regra que o módulo precisa é recriada em arquivos novos dentro dele (cópia verificada, sem alterar o comportamento). O import-linter falha se isso for violado.
- Do código existente, o módulo novo usa só a **base compartilhada**: `app.models` (tabelas), `app.database`/`app.dependencies.get_db` (sessão), `app.auth.get_current_user` (login) e `app.config` (`.env`). Só `infrastructure/` usa `app.models`; só `api/` usa auth, sessão e config. Duplicar essa base criaria dois mapeamentos das mesmas tabelas e duas validações de login.
- Migra-se **uma rota por vez**, e o código legado **não é alterado** durante a migração: a versão nova é escrita ao lado, em `app/<modulo>/`, com testes próprios em `tests/<modulo>/`.
- Enquanto não houver aprovação explícita, o router novo **não** é registrado em `main.py`; a rota em produção continua a legada. Os testes de API do módulo montam um app próprio com o router novo (ver `tests/consulta/api/conftest.py`).
- Só depois da aprovação, em um trabalho separado, o router novo substitui o antigo em `main.py` e o código legado da rota é removido.
- Migrações Alembic e nomes de tabela não mudam por causa da refatoração.

## 8. Decisões registradas

| Decisão | Motivo |
|---|---|
| Entidades de domínio separadas dos models SQLAlchemy em `analise` e `acervo`; nos demais módulos o model pode ser usado pelo repository e convertido em DTO na saída do caso de uso. | Só `Caso` e `Documento` têm ciclo de vida rico; separar todos dobraria o código sem ganho. |
| `typing.Protocol` para portas, sem ABC. Implementações de produção **declaram** a porta herdando dela; fakes de teste não precisam herdar. | A herança deixa visível qual contrato a classe cumpre e permite ao pyright conferir as assinaturas; os fakes continuam simples. |
| Pyright (modo padrão) no código novo, no hook de parada. Modo strict adiado. | Garante que as implementações cumprem as portas; o strict exige tipar antes o `Fonte`. |
| Injeção pelo `Depends` do FastAPI, sem container de DI. | O FastAPI já resolve a composição. |
| A regra de dependência é verificada pelo `import-linter` (`pyproject.toml`). | Regra que não falha no CI não é regra. |
| A Consulta gera respostas **somente pelo Gemini**; não há geração local (Ollama) nem fallback para outro provedor. Sem disponibilidade ou sem evidência validada, o resultado é `BASE_INSUFICIENTE` com orientação ao ADMIN. | Direção do produto desde `c368c81`; ver [IA_EXTERNA_ACERVOS_E_ANALISE_PRIVADA.md](IA_EXTERNA_ACERVOS_E_ANALISE_PRIVADA.md). |
| O caso de uso `RealizarConsulta` segue esta sequência, cada passo atrás de uma porta ou domain service: (1) guarda de privacidade da pergunta e do histórico (`consulta_publica_segura`), recusando dados pessoais antes de qualquer chamada externa; (2) verificação de disponibilidade do provedor; (3) conversa e contexto de esclarecimento pendente; (4) recuperação local de trechos institucionais aprovados e liberados (`BuscaBaseInstitucional`); (5) síntese pelo Gemini com essas evidências (`SintetizadorComEvidencias`) ou, sem candidatos locais, File Search (`ConsultaArquivosExterna`); (6) validação local de idioma, pedido de esclarecimento e citações antes de exibir; (7) registro no histórico. | Torna explícita a ordem das guardas, para que nenhuma refatoração envie conteúdo ao provedor antes da checagem de privacidade nem exiba resposta sem citação validada. |
| A validação de citações, idioma e escopo é domínio da Consulta e independe do provedor. Gateways apenas devolvem texto e fontes; quem decide se a resposta é exibível é o domínio. | Trocar ou atualizar o provedor não pode afrouxar a verificação. |
| Cada provedor de IA fica numa ACL em `infrastructure/ia/<provedor>/`; o resto do módulo não conhece nome, SDK, prompts específicos nem formato de resposta do provedor. Mensagens ao usuário recebem o nome do provedor como parâmetro. A escolha da IA acontece só em `api/dependencies.py`. Verificado pelo `import-linter`. | Trocar de IA vira escrever um adaptador novo, sem mexer em domínio nem caso de uso; com o Gemini, textos e histórico continuam idênticos aos atuais. |

Para mudar uma decisão, atualize esta tabela no mesmo trabalho que muda o código.

Ver também: [BACKEND_TESTES.md](BACKEND_TESTES.md) e, como exemplo concreto desta especificação, [CONSULTA_MODULO.md](CONSULTA_MODULO.md).
