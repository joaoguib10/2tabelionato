"""Portas da Consulta: o que o caso de uso precisa do mundo externo."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.consulta.application.dtos import NovoRegistroConsulta
from app.consulta.domain.entidades import Conversa
from app.consulta.domain.valores import (
    DescricaoProvedor,
    Fonte,
    RegistroConversa,
    RespostaProvedor,
)


@dataclass(frozen=True)
class ConfiguracaoConsulta:
    provedor: DescricaoProvedor
    prompt_version: str
    tiers: tuple[str, ...] = ("BASE_INSTITUCIONAL",)


class DisponibilidadeProvedor(Protocol):
    def disponivel(self) -> bool: ...


class BuscaBaseInstitucional(Protocol):
    def buscar(self, consulta: str, limite: int) -> list[Fonte]:
        """Trechos locais aprovados e liberados para a Consulta externa."""
        ...


class SintetizadorComEvidencias(Protocol):
    def sintetizar(
        self,
        pergunta: str,
        fontes: list[Fonte],
        *,
        historico: str,
        texto_para_verificacao: str,
    ) -> RespostaProvedor | None:
        """Gera a resposta a partir das evidências locais. Falha: ProvedorIndisponivel."""
        ...


class ConsultaArquivosExterna(Protocol):
    def consultar(
        self,
        pergunta: str,
        tier: str,
        *,
        historico: str,
        texto_para_verificacao: str,
    ) -> RespostaProvedor | None:
        """Busca e responde no índice externo. Falha: ProvedorIndisponivel."""
        ...


class ConversaRepository(Protocol):
    def obter_do_usuario(
        self, conversa_id: UUID, usuario_id: UUID
    ) -> Conversa | None: ...

    def criar(self, usuario_id: UUID, titulo: str) -> Conversa: ...

    def salvar(self, conversa: Conversa) -> None: ...


class HistoricoConsultaRepository(Protocol):
    def registros_recentes(
        self, conversa_id: UUID, limite: int
    ) -> Sequence[RegistroConversa]:
        """Do mais recente ao mais antigo."""
        ...

    def perguntas_recentes(self, conversa_id: UUID, limite: int) -> Sequence[str]:
        """Do mais recente ao mais antigo."""
        ...

    def registrar(self, registro: NovoRegistroConsulta) -> UUID: ...
