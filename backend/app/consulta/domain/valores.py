"""Value objects da Consulta."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

# Fonte recuperada no formato herdado do legado: fonte_id, chunk_id, documento_id,
# documento, versao_documento, pagina, localizacao, posicao, artigo, conteudo,
# similaridade, natureza_fonte. As regras de citação dependem desse formato; a
# troca por dataclass é a etapa 6 do plano de refatoração.
Fonte = dict[str, Any]


class SituacaoResposta(StrEnum):
    # "SUFFICIENTE" com dois F é o valor gravado no banco e exposto na API.
    EVIDENCIA_SUFICIENTE = "EVIDENCIA_SUFFICIENTE"
    EVIDENCIA_PARCIAL = "EVIDENCIA_PARCIAL"
    BASE_INSUFICIENTE = "BASE_INSUFICIENTE"
    ESCLARECIMENTO_NECESSARIO = "ESCLARECIMENTO_NECESSARIO"


@dataclass(frozen=True)
class RespostaProvedor:
    """Texto devolvido pelo provedor e as fontes que ele declarou usar."""

    texto: str
    fontes: list[Fonte]


@dataclass(frozen=True)
class MensagemHistorico:
    papel: str
    conteudo: str


@dataclass(frozen=True)
class RegistroConversa:
    """Pergunta e resposta já registradas em uma conversa."""

    pergunta: str
    resposta: str
    situacao: str


@dataclass(frozen=True)
class MetadadosIA:
    modelo: str
    prompt_version: str
    parametros: dict[str, str | None]
    tipo_tarefa: str = "CONSULTA"


@dataclass(frozen=True)
class ContextoEsclarecimento:
    """Retomada da pergunta original depois que o usuário respondeu a um esclarecimento."""

    pergunta_original: str
    consulta_recuperacao: str
    pergunta_para_ia: str
    perguntas_respondidas: list[str]
    contexto_confirmado: str


@dataclass(frozen=True)
class DescricaoProvedor:
    """Como o provedor de IA aparece para o usuário e no histórico.

    Fornecida pela camada anticorrupção do provedor (infrastructure/ia/<provedor>),
    para que o domínio não conheça o nome de nenhuma IA específica.
    """

    nome: str  # nome exibido nas mensagens ao usuário
    modelo: str
    provedor_sintese: str  # rótulo no histórico quando há evidência local
    provedor_arquivos: str  # rótulo no histórico quando a busca é no índice externo
    metodo_sintese: str
    metodo_arquivos: str
