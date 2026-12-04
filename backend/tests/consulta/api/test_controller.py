"""Rotas POST /api/consultar e /stream com repositórios reais e Gemini falso."""

import json
import uuid

import pytest
from app.consulta.api.dependencies import (
    configuracao_consulta,
    executor_isolado,
    realizar_consulta,
)
from app.consulta.application.use_cases.realizar_consulta import RealizarConsulta
from app.consulta.domain.valores import RespostaProvedor
from app.consulta.infrastructure.repositories.conversas import (
    SqlAlchemyConversaRepository,
)
from app.consulta.infrastructure.repositories.historico import (
    SqlAlchemyHistoricoConsultaRepository,
)
from app.dependencies import get_db
from app.models import ConsultaFonte, ConsultaHistorico, Documento, DocumentoChunk
from app.shared.erros import NaoAutenticado
from app.shared.sqlalchemy_unidade_de_trabalho import SqlAlchemyUnidadeDeTrabalho
from fastapi import Depends
from sqlalchemy.orm import Session
from tests.consulta.fakes import (
    RESPOSTA_CITADA,
    BuscaFixa,
    ProvedorFalso,
    fonte_ficticia,
)


@pytest.fixture()
def provedor():
    return ProvedorFalso()


@pytest.fixture()
def busca():
    return BuscaFixa()


@pytest.fixture()
def gemini_falso(client, provedor, busca):
    """Troca só as portas externas; banco, repositórios e UoW são os reais."""

    def montar(db: Session = Depends(get_db)) -> RealizarConsulta:
        return RealizarConsulta(
            disponibilidade=provedor,
            busca=busca,
            sintetizador=provedor,
            arquivos=provedor,
            conversas=SqlAlchemyConversaRepository(db),
            historico=SqlAlchemyHistoricoConsultaRepository(db),
            uow=SqlAlchemyUnidadeDeTrabalho(db),
            configuracao=configuracao_consulta(),
        )

    client.app.dependency_overrides[realizar_consulta] = montar
    yield
    client.app.dependency_overrides.pop(realizar_consulta, None)


def _chunk_aprovado(db, usuario_factory):
    admin = usuario_factory(f"admin-{uuid.uuid4().hex[:6]}", role="ADMIN")
    documento = Documento(
        titulo="Orientação sintética de compra e venda",
        tipo="ENTENDIMENTO",
        situacao="APROVADO",
        nome_arquivo="orientacao-sintetica.txt",
        caminho_arquivo="somente-teste",
        criado_por=admin.id,
        ativo=True,
        status="PRONTO",
        situacao_extracao="PROCESSADO_COMPLETO",
        status_seguranca="LIBERADO",
    )
    db.add(documento)
    db.flush()
    chunk = DocumentoChunk(
        documento_id=documento.id,
        pagina=1,
        posicao=1,
        conteudo=fonte_ficticia()["conteudo"],
    )
    db.add(chunk)
    db.commit()
    return fonte_ficticia(chunk_id=str(chunk.id), documento_id=str(documento.id))


def test_consulta_exige_autenticacao(client):
    resposta = client.post("/api/consultar", json={"consulta": "Pergunta geral?"})

    assert resposta.status_code == 401


def test_consulta_validada_e_gravada_no_historico_com_fontes(
    client, db, usuario_factory, auth_headers, gemini_falso, provedor, busca
):
    usuario = usuario_factory("consulta-api-sucesso")
    fonte = _chunk_aprovado(db, usuario_factory)
    busca.fontes = [fonte]
    provedor.respostas = [RespostaProvedor(texto=RESPOSTA_CITADA, fontes=[fonte])]

    resposta = client.post(
        "/api/consultar",
        headers=auth_headers(usuario),
        json={"consulta": "Precisa conferir a matrícula na compra e venda?"},
    )

    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["situacao_resposta"] == "EVIDENCIA_SUFFICIENTE"
    assert dados["confiavel"] is True
    assert dados["citacoes_verificadas"] == [fonte["fonte_id"]]
    assert dados["resultados"][0]["fonte_id"] == fonte["fonte_id"]
    assert dados["conversa_id"]

    registro = db.query(ConsultaHistorico).one()
    assert str(registro.id) == dados["id"]
    assert registro.modelo_ia == configuracao_consulta().provedor.modelo
    assert registro.parametros_ia["tier"] == "BASE_INSTITUCIONAL"
    assert json.loads(registro.fonte_ids) == [fonte["fonte_id"]]
    fonte_gravada = db.query(ConsultaFonte).one()
    assert fonte_gravada.trecho == fonte["conteudo"]
    assert fonte_gravada.citada is True
    assert str(fonte_gravada.chunk_id) == fonte["chunk_id"]


def test_sem_evidencia_consulta_a_base_institucional_e_registra_limite(
    client, usuario_factory, auth_headers, gemini_falso, provedor
):
    usuario = usuario_factory("consulta-api-sem-evidencia")

    resposta = client.post(
        "/api/consultar",
        headers=auth_headers(usuario),
        json={"consulta": "Quais são os requisitos gerais da escritura pública?"},
    )

    assert resposta.status_code == 200
    assert [tipo for tipo, _ in provedor.chamadas] == ["arquivos:BASE_INSTITUCIONAL"]
    assert resposta.json()["situacao_resposta"] == "BASE_INSUFICIENTE"
    assert resposta.json()["resultados"] == []


def test_pergunta_com_identificador_nao_chama_o_provedor(
    client, db, usuario_factory, auth_headers, gemini_falso, provedor
):
    usuario = usuario_factory("consulta-api-dado-privado")

    resposta = client.post(
        "/api/consultar",
        headers=auth_headers(usuario),
        json={"consulta": "Confira o CPF 123.456.789-00 nesta escritura."},
    )

    assert resposta.status_code == 200
    assert resposta.json()["situacao_resposta"] == "BASE_INSUFICIENTE"
    assert provedor.chamadas == []
    assert db.query(ConsultaHistorico).count() == 1


def test_conversa_inexistente_responde_404(
    client, usuario_factory, auth_headers, gemini_falso
):
    usuario = usuario_factory("consulta-api-conversa")

    resposta = client.post(
        "/api/consultar",
        headers=auth_headers(usuario),
        json={"consulta": "Pergunta geral?", "conversa_id": str(uuid.uuid4())},
    )

    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Conversa não encontrada."}


def _eventos_sse(corpo: str) -> list[dict]:
    return [
        json.loads(linha.removeprefix("data: "))
        for linha in corpo.splitlines()
        if linha.startswith("data: ")
    ]


def test_stream_entrega_resultado_em_evento_final(
    client,
    usuario_factory,
    auth_headers,
    gemini_falso,
    provedor,
    testing_session_factory,
):
    usuario = usuario_factory("consulta-api-stream")

    def executar(entrada):
        with testing_session_factory() as sessao:
            return client.app.dependency_overrides[realizar_consulta](sessao).executar(
                entrada
            )

    client.app.dependency_overrides[executor_isolado] = lambda: executar
    try:
        resposta = client.post(
            "/api/consultar/stream",
            headers=auth_headers(usuario),
            json={"consulta": "Pergunta geral sobre escritura?"},
        )
    finally:
        client.app.dependency_overrides.pop(executor_isolado, None)

    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/event-stream")
    assert resposta.text.startswith(": consulta recebida")
    (evento,) = _eventos_sse(resposta.text)
    assert evento["type"] == "result"
    assert evento["result"]["situacao_resposta"] == "BASE_INSUFICIENTE"


def test_stream_converte_erro_de_dominio_em_evento_de_erro(
    client, usuario_factory, auth_headers
):
    usuario = usuario_factory("consulta-api-stream-erro")

    def expirada(_entrada):
        raise NaoAutenticado("Sessão expirada.")

    client.app.dependency_overrides[executor_isolado] = lambda: expirada
    try:
        resposta = client.post(
            "/api/consultar/stream",
            headers=auth_headers(usuario),
            json={"consulta": "Pergunta geral?"},
        )
    finally:
        client.app.dependency_overrides.pop(executor_isolado, None)

    assert _eventos_sse(resposta.text) == [
        {"type": "error", "message": "Sessão expirada."}
    ]
