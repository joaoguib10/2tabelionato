"""Persistência do histórico de consultas e das fontes citadas."""

import json
import uuid
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from app.consulta.application.dtos import NovoRegistroConsulta
from app.consulta.application.ports import HistoricoConsultaRepository
from app.consulta.domain.valores import (
    Fonte,
    MetadadosIA,
    RegistroConversa,
    SituacaoResposta,
)
from app.models import ConsultaFonte, ConsultaHistorico, ConversacaoConsulta, utc_now


def _uuid_ou_none(valor: object) -> UUID | None:
    return uuid.UUID(str(valor)) if valor else None


def _versao_do_modelo(modelo: str | None) -> str | None:
    return modelo.rsplit(":", 1)[1] if modelo and ":" in modelo else None


class SqlAlchemyHistoricoConsultaRepository(HistoricoConsultaRepository):
    def __init__(self, sessao: Session):
        self._sessao = sessao

    def _recentes(self, conversa_id: UUID, limite: int):
        return (
            self._sessao.query(ConsultaHistorico)
            .filter(ConsultaHistorico.conversa_id == conversa_id)
            .order_by(ConsultaHistorico.created_at.desc(), ConsultaHistorico.id.desc())
            .limit(limite)
        )

    def registros_recentes(
        self, conversa_id: UUID, limite: int
    ) -> Sequence[RegistroConversa]:
        return [
            RegistroConversa(
                pergunta=registro.pergunta,
                resposta=registro.resposta,
                situacao=registro.situacao_resposta,
            )
            for registro in self._recentes(conversa_id, limite).all()
        ]

    def perguntas_recentes(self, conversa_id: UUID, limite: int) -> Sequence[str]:
        return [registro.pergunta for registro in self._recentes(conversa_id, limite)]

    def registrar(self, registro: NovoRegistroConsulta) -> UUID:
        modelo = self._novo_historico(registro, registro.metadados)
        self._sessao.add(modelo)
        conversa = self._sessao.get(ConversacaoConsulta, registro.conversa_id)
        if conversa is not None:
            conversa.updated_at = utc_now()
        self._sessao.flush()
        citadas = set(registro.citacoes)
        for fonte in registro.fontes:
            self._sessao.add(self._nova_fonte(modelo.id, fonte, citadas))
        self._sessao.flush()
        return modelo.id

    @staticmethod
    def _novo_historico(
        registro: NovoRegistroConsulta, metadados: MetadadosIA | None
    ) -> ConsultaHistorico:
        return ConsultaHistorico(
            usuario_id=registro.usuario_id,
            conversa_id=registro.conversa_id,
            pergunta=registro.pergunta,
            resposta=registro.resposta,
            confianca=registro.confianca,
            confiavel=registro.situacao == SituacaoResposta.EVIDENCIA_SUFICIENTE,
            situacao_resposta=registro.situacao,
            fonte_ids=json.dumps(registro.citacoes),
            tipo_tarefa=metadados.tipo_tarefa if metadados else "CONSULTA",
            prompt_version=metadados.prompt_version if metadados else None,
            modelo_ia=metadados.modelo if metadados else None,
            modelo_versao=_versao_do_modelo(metadados.modelo if metadados else None),
            parametros_ia=dict(metadados.parametros) if metadados else None,
        )

    @staticmethod
    def _nova_fonte(
        consulta_id: UUID, fonte: Fonte, citadas: set[str]
    ) -> ConsultaFonte:
        return ConsultaFonte(
            consulta_id=consulta_id,
            chunk_id=_uuid_ou_none(fonte.get("chunk_id")),
            documento_id=_uuid_ou_none(fonte.get("documento_id")),
            fonte_id=fonte["fonte_id"],
            titulo_documento=fonte["documento"],
            versao_documento=fonte.get("versao_documento"),
            pagina=fonte.get("pagina"),
            localizacao=fonte.get("localizacao"),
            artigo=fonte.get("artigo"),
            trecho=fonte["conteudo"],
            pontuacao=fonte["similaridade"],
            citada=fonte["fonte_id"] in citadas,
            recuperada=True,
        )
