"""ACL do Gemini com o SDK substituído por um dublê na fronteira."""

import copy

import pytest
from app.consulta.domain.erros import ProvedorIndisponivel
from app.consulta.domain.servicos.prompts import SYSTEM_INSTRUCTION_SINTESE
from app.consulta.infrastructure.ia.gemini.adaptador import GeminiConsulta
from app.consulta.infrastructure.ia.gemini.configuracao import ConfiguracaoGemini
from app.consulta.infrastructure.ia.gemini.prompts import (
    SYSTEM_INSTRUCTION_FILE_SEARCH,
)

CONFIGURACAO = ConfiguracaoGemini(
    habilitado=True,
    nivel_gratuito_confirmado=True,
    chave="chave-de-teste",
    modelo="gemini-teste",
    timeout_segundos=30,
)


class _Interacao:
    def __init__(self, dados):
        self._dados = dados
        self.output_text = dados.get("output_text", "")

    def model_dump(self, **_):
        return copy.deepcopy(self._dados)


class ClienteGeminiFalso:
    def __init__(self, dados=None, erro: Exception | None = None):
        self.dados = dados or {}
        self.erro = erro
        self.chamadas: list[dict] = []
        self.interactions = self

    def create(self, **argumentos):
        self.chamadas.append(argumentos)
        if self.erro:
            raise self.erro
        return _Interacao(self.dados)


def gateway(db, cliente, configuracao=CONFIGURACAO) -> GeminiConsulta:
    return GeminiConsulta(db, configuracao, fabrica_cliente=lambda _c: cliente)


def _citacao(arquivo: str, trecho: str, chave: str = "file_name") -> dict:
    return {"type": "file_citation", chave: arquivo, "source": trecho}


def _interacao_com(*anotacoes) -> dict:
    return {
        "output_text": "A matrícula atualizada deve ser apresentada.",
        "steps": [
            {
                "type": "model_output",
                "content": [{"type": "text", "text": "x", "annotations": anotacoes}],
            }
        ],
    }


@pytest.mark.parametrize(
    ("chave", "nivel_gratuito", "habilitado"),
    [("", True, True), ("k", False, True), ("k", True, False)],
)
def test_indisponivel_sem_chave_nivel_gratuito_ou_habilitacao(
    db, chave, nivel_gratuito, habilitado
):
    configuracao = ConfiguracaoGemini(habilitado, nivel_gratuito, chave, "m", 30)

    assert gateway(db, ClienteGeminiFalso(), configuracao).disponivel() is False


def test_file_search_mantem_so_citacoes_comprovadas_na_versao_local(db, acervo):
    cliente = ClienteGeminiFalso(
        _interacao_com(
            _citacao(
                "files/doc-1",
                "a matrícula atualizada deve ser apresentada para confirmar "
                "a titularidade do vendedor",
            ),
            _citacao(
                "files/rev-1",
                "confira sempre a matrícula atualizada e a certidão de ônus reais",
                chave="document_uri",
            ),
            _citacao("files/doc-1", "trecho inventado que não existe na página local"),
            _citacao("files/outro", "fonte que não pertence ao acervo liberado aqui"),
        )
    )

    resposta = gateway(db, cliente).consultar(
        "Precisa conferir a matrícula na compra e venda?",
        "BASE_INSTITUCIONAL",
        historico="",
        texto_para_verificacao="Precisa conferir a matrícula na compra e venda?",
    )

    por_id = {fonte["fonte_id"]: fonte for fonte in resposta.fontes}
    assert set(por_id) == {
        f"FONTE-{acervo.fonte_documento.id}",
        f"FONTE-{acervo.fonte_revisao.id}",
    }
    documento = por_id[f"FONTE-{acervo.fonte_documento.id}"]
    assert documento["artigo"] == "Art. 10"
    assert documento["chunk_id"] == str(acervo.chunk_art10.id)
    assert documento["conteudo"] == acervo.chunk_art10.conteudo
    revisao = por_id[f"FONTE-{acervo.fonte_revisao.id}"]
    assert revisao["natureza_fonte"] == "Resposta humana revisada pelo ADMIN"
    (chamada,) = cliente.chamadas
    assert chamada["system_instruction"] == SYSTEM_INSTRUCTION_FILE_SEARCH
    assert chamada["tools"] == [
        {"type": "file_search", "file_search_store_names": ["stores/institucional"]}
    ]


def test_file_search_por_tier_filtra_metadados_e_fontes(db, acervo):
    cliente = ClienteGeminiFalso(
        _interacao_com(
            _citacao(
                "files/rev-1",
                "confira sempre a matrícula atualizada e a certidão de ônus reais",
            )
        )
    )

    resposta = gateway(db, cliente).consultar(
        "Precisa conferir a matrícula?",
        "DOCUMENTOS",
        historico="",
        texto_para_verificacao="Precisa conferir a matrícula?",
    )

    assert resposta is None
    assert cliente.chamadas[0]["tools"][0]["metadata_filter"] == 'tier = "DOCUMENTOS"'


def test_versao_local_alterada_invalida_a_citacao(db, acervo):
    acervo.fonte_documento.versao_hash = "hash-de-outra-versao"
    db.commit()
    cliente = ClienteGeminiFalso(
        _interacao_com(
            _citacao(
                "files/doc-1",
                "a matrícula atualizada deve ser apresentada para confirmar "
                "a titularidade do vendedor",
            )
        )
    )

    assert (
        gateway(db, cliente).consultar(
            "Precisa conferir a matrícula?",
            "BASE_INSTITUCIONAL",
            historico="",
            texto_para_verificacao="Precisa conferir a matrícula?",
        )
        is None
    )


def test_texto_com_dado_pessoal_nao_e_enviado(db, acervo):
    cliente = ClienteGeminiFalso()
    pergunta = "Confira o CPF 123.456.789-00"

    assert (
        gateway(db, cliente).consultar(
            pergunta,
            "BASE_INSTITUCIONAL",
            historico="",
            texto_para_verificacao=pergunta,
        )
        is None
    )
    assert (
        gateway(db, cliente).sintetizar(
            pergunta, [{"conteudo": "x"}], historico="", texto_para_verificacao=pergunta
        )
        is None
    )
    assert cliente.chamadas == []


def test_historico_com_dado_pessoal_e_descartado_antes_do_envio(db, acervo):
    cliente = ClienteGeminiFalso(_interacao_com())

    gateway(db, cliente).consultar(
        "Precisa conferir a matrícula?",
        "BASE_INSTITUCIONAL",
        historico="USUARIO: meu caso concreto",
        texto_para_verificacao="Precisa conferir a matrícula?",
    )

    assert "meu caso concreto" not in cliente.chamadas[0]["input"]


def test_sem_indice_remoto_ativo_nao_chama_o_provedor(db, acervo):
    from app.models import IAExternaStore

    db.query(IAExternaStore).update({"status": "PENDENTE"})
    db.commit()
    cliente = ClienteGeminiFalso()

    assert (
        gateway(db, cliente).consultar(
            "Pergunta geral?",
            "BASE_INSTITUCIONAL",
            historico="",
            texto_para_verificacao="Pergunta geral?",
        )
        is None
    )
    assert cliente.chamadas == []


def test_falha_do_sdk_vira_provedor_indisponivel(db, acervo):
    cliente = ClienteGeminiFalso(erro=TimeoutError("lento"))

    with pytest.raises(ProvedorIndisponivel) as erro:
        gateway(db, cliente).consultar(
            "Pergunta geral?",
            "BASE_INSTITUCIONAL",
            historico="",
            texto_para_verificacao="Pergunta geral?",
        )
    assert erro.value.tipo_causa == "TimeoutError"

    with pytest.raises(ProvedorIndisponivel):
        gateway(db, cliente).sintetizar(
            "Pergunta geral?",
            [{"conteudo": "x"}],
            historico="",
            texto_para_verificacao="Pergunta geral?",
        )


@pytest.mark.parametrize(
    ("pergunta", "nivel", "fontes_esperadas"),
    [
        ("A matrícula precisa estar atualizada?", "minimal", 1),
        ("Quais documentos são necessários para inventário extrajudicial?", "low", 2),
    ],
)
def test_sintese_ajusta_raciocinio_e_limite_de_contexto(
    db, pergunta, nivel, fontes_esperadas
):
    cliente = ClienteGeminiFalso({"output_text": "  Síntese em português.  "})
    fontes = [
        {
            "fonte_id": f"FONTE-{indice}",
            "documento": f"Fonte institucional {indice}",
            "natureza_fonte": "Entendimento administrativo publicado",
            "pagina": indice,
            "artigo": None,
            "conteudo": "Trecho institucional. " * 190,
        }
        for indice in range(1, 4)
    ]

    resposta = gateway(db, cliente).sintetizar(
        pergunta, fontes, historico="", texto_para_verificacao=pergunta
    )

    assert resposta.texto == "Síntese em português."
    assert len(resposta.fontes) == fontes_esperadas
    assert resposta.fontes[0]["id_contexto"] == "FONTE-1"
    (chamada,) = cliente.chamadas
    assert chamada["generation_config"] == {"thinking_level": nivel}
    assert chamada["system_instruction"] == SYSTEM_INSTRUCTION_SINTESE
    assert chamada["model"] == "gemini-teste"
    assert f"PERGUNTA:\n{pergunta}" in chamada["input"]
