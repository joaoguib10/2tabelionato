"""Entrada e saída dos casos de uso da Consulta."""

from dataclasses import dataclass, field
from uuid import UUID

from app.consulta.domain.valores import Fonte, MensagemHistorico, MetadadosIA


@dataclass(frozen=True)
class RealizarConsultaEntrada:
    usuario_id: UUID
    consulta: str
    conversa_id: UUID | None = None
    historico: tuple[MensagemHistorico, ...] = ()


@dataclass(frozen=True)
class RealizarConsultaSaida:
    id: UUID
    conversa_id: UUID
    consulta: str
    resposta: str
    confianca: float
    confiavel: bool
    situacao_resposta: str
    citacoes_verificadas: list[str] = field(default_factory=list)
    resultados: list[Fonte] = field(default_factory=list)


@dataclass(frozen=True)
class NovoRegistroConsulta:
    """O que o histórico precisa gravar de uma consulta respondida."""

    usuario_id: UUID
    conversa_id: UUID
    pergunta: str
    resposta: str
    confianca: float
    situacao: str
    fontes: list[Fonte]
    citacoes: list[str]
    metadados: MetadadosIA | None = None
