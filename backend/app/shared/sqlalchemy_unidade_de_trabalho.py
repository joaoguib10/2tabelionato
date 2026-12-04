"""Implementação SQLAlchemy da unidade de trabalho."""

from sqlalchemy.orm import Session

from app.shared.unidade_de_trabalho import UnidadeDeTrabalho


class SqlAlchemyUnidadeDeTrabalho(UnidadeDeTrabalho):
    def __init__(self, sessao: Session):
        self._sessao = sessao

    def commit(self) -> None:
        self._sessao.commit()

    def rollback(self) -> None:
        self._sessao.rollback()
