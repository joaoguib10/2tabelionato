"""Persistência das conversas da Consulta."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.consulta.application.ports import ConversaRepository
from app.consulta.domain.entidades import Conversa
from app.models import ConversacaoConsulta, utc_now


def _para_entidade(modelo: ConversacaoConsulta) -> Conversa:
    return Conversa(
        id=modelo.id,
        usuario_id=modelo.usuario_id,
        titulo=modelo.titulo,
        arquivada=modelo.arquivada_em is not None,
    )


class SqlAlchemyConversaRepository(ConversaRepository):
    def __init__(self, sessao: Session):
        self._sessao = sessao

    def obter_do_usuario(self, conversa_id: UUID, usuario_id: UUID) -> Conversa | None:
        modelo = (
            self._sessao.query(ConversacaoConsulta)
            .filter(
                ConversacaoConsulta.id == conversa_id,
                ConversacaoConsulta.usuario_id == usuario_id,
            )
            .first()
        )
        return _para_entidade(modelo) if modelo is not None else None

    def criar(self, usuario_id: UUID, titulo: str) -> Conversa:
        modelo = ConversacaoConsulta(usuario_id=usuario_id, titulo=titulo)
        self._sessao.add(modelo)
        self._sessao.flush()
        return _para_entidade(modelo)

    def salvar(self, conversa: Conversa) -> None:
        modelo = self._sessao.get(ConversacaoConsulta, conversa.id)
        if modelo is None:
            return
        modelo.titulo = conversa.titulo
        if not conversa.arquivada:
            modelo.arquivada_em = None
        elif modelo.arquivada_em is None:
            modelo.arquivada_em = utc_now()
