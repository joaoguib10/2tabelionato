"""Entidades da Consulta."""

from dataclasses import dataclass
from uuid import UUID


@dataclass
class Conversa:
    id: UUID
    usuario_id: UUID
    titulo: str
    arquivada: bool = False

    def retomar(self) -> None:
        """Continuar uma conversa arquivada a traz de volta para a lista ativa."""
        self.arquivada = False
