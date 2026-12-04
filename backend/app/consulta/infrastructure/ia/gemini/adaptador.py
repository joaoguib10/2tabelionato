"""Adaptador do Gemini para as portas de IA da Consulta.

Traduz as portas neutras (síntese com evidências, busca no índice externo,
disponibilidade) para chamadas do SDK do Gemini, e a resposta do Gemini de volta
para RespostaProvedor. Trocar de IA = escrever outro adaptador com as mesmas portas.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.consulta.application.ports import (
    ConsultaArquivosExterna,
    DisponibilidadeProvedor,
    SintetizadorComEvidencias,
)
from app.consulta.domain.erros import ProvedorIndisponivel
from app.consulta.domain.servicos.conversa import consulta_e_complexa
from app.consulta.domain.servicos.privacidade import consulta_publica_segura
from app.consulta.domain.servicos.prompts import (
    SYSTEM_INSTRUCTION_SINTESE,
    montar_evidencias_sintese,
    prompt_sintese,
)
from app.consulta.domain.valores import Fonte, RespostaProvedor
from app.consulta.infrastructure.ia.gemini.cliente import cliente_real
from app.consulta.infrastructure.ia.gemini.configuracao import ConfiguracaoGemini
from app.consulta.infrastructure.ia.gemini.prompts import (
    SYSTEM_INSTRUCTION_FILE_SEARCH,
    build_consulta_file_search_prompt,
    nivel_raciocinio_sintese,
    orientacao_da_camada,
)
from app.consulta.infrastructure.ia.gemini.tradutor import (
    dados_da_interacao,
    texto_e_citacoes,
)
from app.consulta.infrastructure.repositories.fontes_externas import (
    TIERS_INSTITUCIONAIS,
    SqlAlchemyFontesExternas,
)

logger = logging.getLogger(__name__)

# Recebe a configuração e devolve o cliente do SDK (ou um dublê nos testes).
FabricaCliente = Callable[[ConfiguracaoGemini], Any]


class GeminiConsulta(
    DisponibilidadeProvedor, SintetizadorComEvidencias, ConsultaArquivosExterna
):
    """Disponibilidade, síntese com evidências locais e File Search do Gemini."""

    def __init__(
        self,
        sessao: Session,
        configuracao: ConfiguracaoGemini,
        *,
        fabrica_cliente: FabricaCliente | None = None,
    ):
        self._fontes = SqlAlchemyFontesExternas(sessao)
        self._configuracao = configuracao
        self._fabrica_cliente = fabrica_cliente or cliente_real

    def disponivel(self) -> bool:
        c = self._configuracao
        return bool(c.habilitado and c.nivel_gratuito_confirmado and c.chave)

    def _cliente(self) -> Any:
        if not self.disponivel():
            raise RuntimeError("PROVEDOR_EXTERNO_DESABILITADO")
        return self._fabrica_cliente(self._configuracao)

    def _pode_enviar(self, texto_para_verificacao: str) -> bool:
        # Defesa em profundidade: o caso de uso já aplicou a mesma guarda.
        return self.disponivel() and consulta_publica_segura(texto_para_verificacao)

    def sintetizar(
        self,
        pergunta: str,
        fontes: list[Fonte],
        *,
        historico: str,
        texto_para_verificacao: str,
    ) -> RespostaProvedor | None:
        if not fontes or not self._pode_enviar(texto_para_verificacao):
            return None
        exige_analise = consulta_e_complexa(pergunta)
        montado = montar_evidencias_sintese(fontes, exige_analise=exige_analise)
        if montado is None:
            return None
        contexto, fontes_contexto = montado
        nivel = nivel_raciocinio_sintese(exige_analise=exige_analise)
        inicio = time.perf_counter()
        try:
            resposta = self._cliente().interactions.create(
                model=self._configuracao.modelo,
                store=False,
                input=prompt_sintese(pergunta, historico, contexto),
                system_instruction=SYSTEM_INSTRUCTION_SINTESE,
                generation_config={"thinking_level": nivel},
                timeout=self._configuracao.timeout_segundos,
            )
        except Exception as erro:
            logger.warning(
                "Gemini não sintetizou evidências locais; tipo=%s", type(erro).__name__
            )
            raise ProvedorIndisponivel(
                "O Gemini não concluiu a síntese.", tipo_causa=type(erro).__name__
            ) from erro
        texto = str(getattr(resposta, "output_text", "") or "").strip()
        logger.info(
            "Síntese Gemini concluída com evidências locais: "
            "modelo=%s fontes=%s duracao_s=%.2f nivel=%s",
            self._configuracao.modelo,
            len(fontes_contexto),
            time.perf_counter() - inicio,
            nivel,
        )
        return RespostaProvedor(texto=texto, fontes=fontes_contexto) if texto else None

    def consultar(
        self,
        pergunta: str,
        tier: str,
        *,
        historico: str,
        texto_para_verificacao: str,
    ) -> RespostaProvedor | None:
        if not self._pode_enviar(texto_para_verificacao):
            return None
        if historico and not consulta_publica_segura(historico):
            historico = ""
        consulta_integral = tier == "BASE_INSTITUCIONAL"
        tiers = TIERS_INSTITUCIONAIS if consulta_integral else frozenset({tier})
        if not self._fontes.ha_fontes_indexadas(tiers):
            return None
        store = self._fontes.store_remoto_ativo()
        if store is None:
            return None
        try:
            resposta = self._cliente().interactions.create(
                model=self._configuracao.modelo,
                store=False,
                input=build_consulta_file_search_prompt(
                    pergunta,
                    tier,
                    historico=historico,
                    orientacao_da_camada=orientacao_da_camada(tier),
                ),
                system_instruction=SYSTEM_INSTRUCTION_FILE_SEARCH,
                tools=[_ferramenta_file_search(store, tier, consulta_integral)],
                generation_config={"thinking_level": "medium"},
                timeout=self._configuracao.timeout_segundos,
            )
            texto, citacoes = texto_e_citacoes(dados_da_interacao(resposta))
            fontes_validas = self._fontes.validar_citacoes(citacoes, tiers, pergunta)
        except Exception as erro:
            logger.warning(
                "Consulta externa indisponível; tipo=%s", type(erro).__name__
            )
            raise ProvedorIndisponivel(
                "O Gemini não concluiu a busca.", tipo_causa=type(erro).__name__
            ) from erro
        if not texto or not fontes_validas:
            return None
        return RespostaProvedor(texto=texto, fontes=fontes_validas)


def _ferramenta_file_search(
    store: str, tier: str, consulta_integral: bool
) -> dict[str, Any]:
    ferramenta: dict[str, Any] = {
        "type": "file_search",
        "file_search_store_names": [store],
    }
    if not consulta_integral:
        ferramenta["metadata_filter"] = f'tier = "{tier}"'
    return ferramenta
