"""Contrato HTTP da Consulta. Os modelos são cópia exata dos de app.schemas, para manter a API idêntica."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.consulta.application.dtos import RealizarConsultaEntrada, RealizarConsultaSaida
from app.consulta.domain.valores import MensagemHistorico


class MensagemConsulta(BaseModel):
    papel: str
    conteudo: str = Field(
        min_length=1,
        max_length=6000,
    )

    @field_validator("papel")
    @classmethod
    def validar_papel(
        cls,
        valor: str,
    ) -> str:
        if valor not in {
            "usuario",
            "assistente",
        }:
            raise ValueError("Papel de mensagem inválido.")

        return valor


class ConsultaRequest(BaseModel):
    consulta: str = Field(
        min_length=3,
        max_length=1000,
    )
    historico: list[MensagemConsulta] = Field(
        default_factory=list,
        max_length=10,
    )
    conversa_id: UUID | None = None


class ConsultaResultado(BaseModel):
    fonte_id: str
    documento_id: str | None
    documento: str
    pagina: int | None
    localizacao: str | None
    posicao: int
    artigo: str | None
    capitulo: str | None = None
    secao: str | None = None
    paragrafo: str | None = None
    inciso: str | None = None
    conteudo: str
    similaridade: float


class ConsultaResponse(BaseModel):
    id: str
    conversa_id: str | None = None
    consulta: str
    resposta: str
    confianca: float
    confiavel: bool
    situacao_resposta: str
    citacoes_verificadas: list[str]
    resultados: list[ConsultaResultado]


def entrada_de(dados: ConsultaRequest, usuario_id: UUID) -> RealizarConsultaEntrada:
    return RealizarConsultaEntrada(
        usuario_id=usuario_id,
        consulta=dados.consulta,
        conversa_id=dados.conversa_id,
        historico=tuple(
            MensagemHistorico(papel=mensagem.papel, conteudo=mensagem.conteudo)
            for mensagem in dados.historico
        ),
    )


def resposta_de(saida: RealizarConsultaSaida) -> ConsultaResponse:
    return ConsultaResponse(
        id=str(saida.id),
        conversa_id=str(saida.conversa_id),
        consulta=saida.consulta,
        resposta=saida.resposta,
        confianca=saida.confianca,
        confiavel=saida.confiavel,
        situacao_resposta=saida.situacao_resposta,
        citacoes_verificadas=saida.citacoes_verificadas,
        resultados=[
            ConsultaResultado.model_validate(item) for item in saida.resultados
        ],
    )
