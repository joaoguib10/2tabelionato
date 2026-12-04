"""Composição da Consulta: único ponto que conhece as implementações concretas.

Do código existente, usa só a base compartilhada: configuração (.env), sessão do
banco e modelo de usuário. Nenhuma regra é chamada fora de app.consulta.
"""

from collections.abc import Callable

from fastapi import Depends
from sqlalchemy.orm import Session

from app import config
from app.consulta.application.dtos import RealizarConsultaEntrada, RealizarConsultaSaida
from app.consulta.application.ports import ConfiguracaoConsulta
from app.consulta.application.use_cases.realizar_consulta import RealizarConsulta
from app.consulta.domain.servicos.prompts import CONSULTA_PROMPT_VERSION
from app.consulta.infrastructure.ia.gemini.adaptador import GeminiConsulta
from app.consulta.infrastructure.ia.gemini.configuracao import (
    ConfiguracaoGemini,
    descricao_gemini,
)
from app.consulta.infrastructure.repositories.busca_base_institucional import (
    SqlAlchemyBuscaBaseInstitucional,
)
from app.consulta.infrastructure.repositories.conversas import (
    SqlAlchemyConversaRepository,
)
from app.consulta.infrastructure.repositories.historico import (
    SqlAlchemyHistoricoConsultaRepository,
)
from app.database import SessionLocal
from app.dependencies import get_db
from app.models import Usuario
from app.shared.erros import NaoAutenticado
from app.shared.sqlalchemy_unidade_de_trabalho import SqlAlchemyUnidadeDeTrabalho


def configuracao_consulta() -> ConfiguracaoConsulta:
    return ConfiguracaoConsulta(
        provedor=descricao_gemini(config.GEMINI_MODEL),
        prompt_version=f"consulta_a1_a2_tab.2+{CONSULTA_PROMPT_VERSION}",
    )


def configuracao_gemini() -> ConfiguracaoGemini:
    # Lido a cada requisição, como no fluxo atual: mudanças no módulo de
    # configuração (inclusive em testes) valem sem reiniciar a composição.
    return ConfiguracaoGemini(
        habilitado=config.EXTERNAL_AI_ENABLED,
        nivel_gratuito_confirmado=config.EXTERNAL_AI_FREE_TIER_CONFIRMED,
        chave=config.GEMINI_API_KEY,
        modelo=config.GEMINI_MODEL,
        timeout_segundos=config.EXTERNAL_AI_REQUEST_TIMEOUT_SECONDS,
    )


def montar_realizar_consulta(sessao: Session) -> RealizarConsulta:
    # Escolha da IA: para trocar de provedor, troque o adaptador abaixo e a
    # descrição em configuracao_consulta(); domínio e caso de uso não mudam.
    gemini = GeminiConsulta(sessao, configuracao_gemini())
    return RealizarConsulta(
        disponibilidade=gemini,
        busca=SqlAlchemyBuscaBaseInstitucional(sessao),
        sintetizador=gemini,
        arquivos=gemini,
        conversas=SqlAlchemyConversaRepository(sessao),
        historico=SqlAlchemyHistoricoConsultaRepository(sessao),
        uow=SqlAlchemyUnidadeDeTrabalho(sessao),
        configuracao=configuracao_consulta(),
    )


def realizar_consulta(db: Session = Depends(get_db)) -> RealizarConsulta:
    return montar_realizar_consulta(db)


ExecutorIsolado = Callable[[RealizarConsultaEntrada], RealizarConsultaSaida]


def executar_em_sessao_propria(
    entrada: RealizarConsultaEntrada,
) -> RealizarConsultaSaida:
    """Para o fluxo SSE: roda em outra thread, com sessão própria do banco."""
    sessao = SessionLocal()
    try:
        if sessao.get(Usuario, entrada.usuario_id) is None:
            raise NaoAutenticado("Sessão expirada.")
        return montar_realizar_consulta(sessao).executar(entrada)
    finally:
        sessao.close()


def executor_isolado() -> ExecutorIsolado:
    return executar_em_sessao_propria
