"""Caso de uso: responder uma pergunta da Consulta com fontes institucionais validadas.

Ordem das guardas (BACKEND_CAMADAS.md, seção 8): privacidade, disponibilidade,
esclarecimento pendente, recuperação local, síntese externa e validação local das
citações antes de exibir ou registrar a resposta como confiável.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from time import perf_counter
from uuid import UUID

from app.consulta.application.dtos import (
    NovoRegistroConsulta,
    RealizarConsultaEntrada,
    RealizarConsultaSaida,
)
from app.consulta.application.ports import (
    BuscaBaseInstitucional,
    ConfiguracaoConsulta,
    ConsultaArquivosExterna,
    ConversaRepository,
    DisponibilidadeProvedor,
    HistoricoConsultaRepository,
    SintetizadorComEvidencias,
)
from app.consulta.domain.entidades import Conversa
from app.consulta.domain.erros import ConversaNaoEncontrada
from app.consulta.domain.servicos.checklist import resposta_checklist_satisfatoria
from app.consulta.domain.servicos.citacoes import garantir_citacoes
from app.consulta.domain.servicos.conversa import (
    QUANTIDADE_PERGUNTAS_ANTERIORES,
    QUANTIDADE_REGISTROS_CONVERSA,
    consulta_de_recuperacao,
    consulta_e_complexa,
    contexto_de_esclarecimento_pendente,
    deve_retomar_perguntas_anteriores,
    esclarecimento_ja_respondido,
    extrair_pergunta_esclarecimento,
    formatar_historico_conversa,
    formatar_historico_enviado,
    historico_com_esclarecimentos,
    pergunta_sem_repetir_esclarecimento,
    titulo_conversa,
)
from app.consulta.domain.servicos.desfecho import (
    MENSAGEM_PERGUNTA_COM_DADOS_PESSOAIS,
    marcar_lista_possivelmente_incompleta,
    mensagem_provedor_indisponivel,
    parametros_ia,
    resposta_parcial,
    resposta_sem_evidencia,
)
from app.consulta.domain.servicos.privacidade import consulta_publica_segura
from app.consulta.domain.servicos.texto import resposta_direta_em_portugues
from app.consulta.domain.valores import (
    ContextoEsclarecimento,
    Fonte,
    MetadadosIA,
    RegistroConversa,
    RespostaProvedor,
    SituacaoResposta,
)
from app.shared.erros import ServicoExternoIndisponivel
from app.shared.unidade_de_trabalho import UnidadeDeTrabalho

logger = logging.getLogger(__name__)

LIMITE_FONTES = 6
LIMITE_FONTES_CONSULTA_COMPLEXA = 8


@dataclass(frozen=True)
class _Candidato:
    """Primeira resposta com citações válidas, guardada caso nenhuma seja completa."""

    resposta: str
    citacoes: list[str]
    fontes: list[Fonte]
    tier: str


@dataclass
class _Andamento:
    """Estado de uma execução; não é compartilhado entre consultas."""

    pergunta: str
    usuario_id: UUID
    conversa_id: UUID
    conversa_existente: bool
    registros: Sequence[RegistroConversa]
    historico: str
    inicio: float
    contexto: ContextoEsclarecimento | None = None
    pergunta_recuperacao: str = ""
    pergunta_para_ia: str = ""
    perguntas_respondidas: list[str] = field(default_factory=list)
    historico_para_ia: str = ""
    fontes_locais: list[Fonte] = field(default_factory=list)
    usou_evidencias_locais: bool = False
    interrompida: bool = False
    candidato: _Candidato | None = None


class RealizarConsulta:
    def __init__(
        self,
        *,
        disponibilidade: DisponibilidadeProvedor,
        busca: BuscaBaseInstitucional,
        sintetizador: SintetizadorComEvidencias,
        arquivos: ConsultaArquivosExterna,
        conversas: ConversaRepository,
        historico: HistoricoConsultaRepository,
        uow: UnidadeDeTrabalho,
        configuracao: ConfiguracaoConsulta,
    ):
        self._disponibilidade = disponibilidade
        self._busca = busca
        self._sintetizador = sintetizador
        self._arquivos = arquivos
        self._conversas = conversas
        self._historico = historico
        self._uow = uow
        self._configuracao = configuracao

    def executar(self, entrada: RealizarConsultaEntrada) -> RealizarConsultaSaida:
        andamento = self._iniciar(entrada)
        recusa = self._recusar_se_necessario(andamento)
        if recusa is not None:
            return recusa
        self._aplicar_esclarecimento_pendente(andamento)
        for tier in self._configuracao.tiers:
            saida = self._consultar_tier(andamento, tier)
            if saida is not None:
                return saida
            if andamento.interrompida:
                break
        return self._concluir_sem_resposta_completa(andamento)

    # Preparação

    def _iniciar(self, entrada: RealizarConsultaEntrada) -> _Andamento:
        pergunta = entrada.consulta.strip()
        conversa = self._obter_ou_criar_conversa(entrada, pergunta)
        existente = entrada.conversa_id is not None
        registros = (
            self._historico.registros_recentes(
                conversa.id, QUANTIDADE_REGISTROS_CONVERSA
            )
            if existente
            else ()
        )
        historico = (
            formatar_historico_conversa(registros)
            if existente
            else formatar_historico_enviado(entrada.historico)
        )
        if historico and not consulta_publica_segura(historico):
            historico = ""
        return _Andamento(
            pergunta=pergunta,
            usuario_id=entrada.usuario_id,
            conversa_id=conversa.id,
            conversa_existente=existente,
            registros=registros,
            historico=historico,
            inicio=perf_counter(),
        )

    def _obter_ou_criar_conversa(
        self, entrada: RealizarConsultaEntrada, pergunta: str
    ) -> Conversa:
        if entrada.conversa_id is None:
            return self._conversas.criar(entrada.usuario_id, titulo_conversa(pergunta))
        conversa = self._conversas.obter_do_usuario(
            entrada.conversa_id, entrada.usuario_id
        )
        if conversa is None:
            raise ConversaNaoEncontrada(entrada.conversa_id)
        if conversa.arquivada:
            conversa.retomar()
            self._conversas.salvar(conversa)
        return conversa

    def _recusar_se_necessario(
        self, andamento: _Andamento
    ) -> RealizarConsultaSaida | None:
        # A guarda de privacidade (regra de domínio) vem antes de qualquer chamada ao provedor.
        if not consulta_publica_segura(andamento.pergunta):
            return self._registrar(
                andamento,
                MENSAGEM_PERGUNTA_COM_DADOS_PESSOAIS,
                SituacaoResposta.BASE_INSUFICIENTE,
            )
        if not self._disponibilidade.disponivel():
            return self._registrar(
                andamento,
                mensagem_provedor_indisponivel(self._configuracao.provedor.nome),
                SituacaoResposta.BASE_INSUFICIENTE,
            )
        return None

    def _aplicar_esclarecimento_pendente(self, andamento: _Andamento) -> None:
        contexto = (
            contexto_de_esclarecimento_pendente(andamento.registros, andamento.pergunta)
            if andamento.conversa_existente
            else None
        )
        if contexto and not consulta_publica_segura(contexto.consulta_recuperacao):
            contexto = None
        andamento.contexto = contexto
        andamento.pergunta_recuperacao = (
            contexto.consulta_recuperacao if contexto else andamento.pergunta
        )
        andamento.pergunta_para_ia = (
            contexto.pergunta_para_ia if contexto else andamento.pergunta
        )
        andamento.perguntas_respondidas = (
            list(contexto.perguntas_respondidas) if contexto else []
        )
        andamento.historico_para_ia = historico_com_esclarecimentos(
            andamento.historico, contexto
        )

    # Consulta a um tier

    def _consultar_tier(
        self, andamento: _Andamento, tier: str
    ) -> RealizarConsultaSaida | None:
        resposta = self._obter_resposta(andamento, tier)
        if resposta is None:
            return None
        if not resposta_direta_em_portugues(resposta.texto):
            logger.warning(
                "Resposta externa descartada por idioma ou formato: tier=%s", tier
            )
            return None
        resolvida = self._resolver_esclarecimento_repetido(andamento, tier, resposta)
        if resolvida is None:
            return None
        resposta, esclarecimento = resolvida
        if esclarecimento:
            saida = self._registrar(
                andamento,
                esclarecimento,
                SituacaoResposta.ESCLARECIMENTO_NECESSARIO,
                metadados=self._metadados(andamento, tier),
            )
            logger.info(
                "Consulta pediu esclarecimento: tier=%s duracao_s=%.2f",
                tier,
                perf_counter() - andamento.inicio,
            )
            return saida
        return self._avaliar_citacoes(andamento, tier, resposta)

    def _obter_resposta(
        self, andamento: _Andamento, tier: str
    ) -> RespostaProvedor | None:
        try:
            inicio_recuperacao = perf_counter()
            consulta = self._consulta_de_recuperacao(andamento)
            limite = (
                LIMITE_FONTES_CONSULTA_COMPLEXA
                if consulta_e_complexa(andamento.pergunta_recuperacao)
                else LIMITE_FONTES
            )
            andamento.fontes_locais = self._busca.buscar(consulta, limite)
            logger.info(
                "Recuperação textual local da Consulta: fontes=%s duracao_s=%.2f",
                len(andamento.fontes_locais),
                perf_counter() - inicio_recuperacao,
            )
            if andamento.fontes_locais:
                andamento.usou_evidencias_locais = True
            return self._chamar_provedor(andamento, tier, andamento.pergunta_para_ia)
        except ServicoExternoIndisponivel as erro:
            logger.warning(
                "Gateway %s não concluiu a consulta: tier=%s tipo=%s",
                self._configuracao.provedor.nome,
                tier,
                erro.tipo_causa,
            )
            andamento.interrompida = True
            return None

    def _consulta_de_recuperacao(self, andamento: _Andamento) -> str:
        retomar = deve_retomar_perguntas_anteriores(
            andamento.pergunta,
            andamento.pergunta_recuperacao,
            conversa_existente=andamento.conversa_existente,
            ha_esclarecimento=andamento.contexto is not None,
        )
        anteriores = (
            self._historico.perguntas_recentes(
                andamento.conversa_id, QUANTIDADE_PERGUNTAS_ANTERIORES
            )
            if retomar
            else ()
        )
        return consulta_de_recuperacao(
            andamento.pergunta_recuperacao,
            andamento.historico,
            retomar_perguntas_anteriores=retomar,
            perguntas_anteriores_recentes=anteriores,
        )

    def _chamar_provedor(
        self, andamento: _Andamento, tier: str, pergunta: str
    ) -> RespostaProvedor | None:
        if andamento.fontes_locais:
            return self._sintetizador.sintetizar(
                pergunta,
                andamento.fontes_locais,
                historico=andamento.historico_para_ia,
                texto_para_verificacao=andamento.pergunta_recuperacao,
            )
        return self._arquivos.consultar(
            pergunta,
            tier,
            historico=andamento.historico_para_ia,
            texto_para_verificacao=andamento.pergunta_recuperacao,
        )

    def _resolver_esclarecimento_repetido(
        self, andamento: _Andamento, tier: str, resposta: RespostaProvedor
    ) -> tuple[RespostaProvedor, str | None] | None:
        """Devolve a resposta a usar e o esclarecimento pedido, ou None para descartar."""
        esclarecimento = extrair_pergunta_esclarecimento(resposta.texto)
        if (
            esclarecimento is None
            or andamento.contexto is None
            or not esclarecimento_ja_respondido(
                esclarecimento, andamento.perguntas_respondidas
            )
        ):
            return resposta, esclarecimento
        logger.warning(
            "%s repetiu esclarecimento já respondido; tentando sintetizar novamente.",
            self._configuracao.provedor.nome,
        )
        nova = self._tentar_sem_repetir(andamento, tier, esclarecimento)
        if nova is None:
            return None
        if not resposta_direta_em_portugues(nova.texto):
            logger.warning(
                "Nova síntese após esclarecimento repetido descartada por formato."
            )
            return None
        novo_esclarecimento = extrair_pergunta_esclarecimento(nova.texto)
        if novo_esclarecimento and esclarecimento_ja_respondido(
            novo_esclarecimento, andamento.perguntas_respondidas
        ):
            logger.warning(
                "%s repetiu o mesmo esclarecimento após a nova tentativa.",
                self._configuracao.provedor.nome,
            )
            return None
        return nova, novo_esclarecimento

    def _tentar_sem_repetir(
        self, andamento: _Andamento, tier: str, esclarecimento: str
    ) -> RespostaProvedor | None:
        pergunta = pergunta_sem_repetir_esclarecimento(
            andamento.pergunta_para_ia, esclarecimento
        )
        try:
            return self._chamar_provedor(andamento, tier, pergunta)
        except ServicoExternoIndisponivel as erro:
            logger.warning(
                "Nova síntese após esclarecimento repetido falhou: tipo=%s",
                erro.tipo_causa,
            )
            return None

    def _avaliar_citacoes(
        self, andamento: _Andamento, tier: str, resposta: RespostaProvedor
    ) -> RealizarConsultaSaida | None:
        validada, citacoes, situacao = garantir_citacoes(
            resposta.texto, resposta.fontes, andamento.pergunta_recuperacao
        )
        citadas = [fonte for fonte in resposta.fontes if fonte["fonte_id"] in citacoes]
        if not citacoes or not citadas:
            return None
        completa = resposta_checklist_satisfatoria(
            andamento.pergunta_recuperacao, validada, citadas
        )
        suficiente = situacao == SituacaoResposta.EVIDENCIA_SUFICIENTE
        if suficiente and completa:
            saida = self._registrar(
                andamento,
                validada,
                SituacaoResposta.EVIDENCIA_SUFICIENTE,
                fontes=citadas,
                citacoes=citacoes,
                metadados=self._metadados(andamento, tier),
            )
            logger.info(
                "Consulta %s concluída com fontes verificadas: "
                "tier=%s fontes=%s duracao_s=%.2f",
                self._configuracao.provedor.nome,
                tier,
                len(citadas),
                perf_counter() - andamento.inicio,
            )
            return saida
        if andamento.candidato is None:
            if suficiente:
                validada = marcar_lista_possivelmente_incompleta(validada)
            andamento.candidato = _Candidato(validada, citacoes, citadas, tier)
        return None

    # Desfecho

    def _concluir_sem_resposta_completa(
        self, andamento: _Andamento
    ) -> RealizarConsultaSaida:
        candidato = andamento.candidato
        if candidato is not None:
            saida = self._registrar(
                andamento,
                resposta_parcial(
                    candidato.resposta,
                    consulta_interrompida=andamento.interrompida,
                    nome_provedor=self._configuracao.provedor.nome,
                ),
                SituacaoResposta.EVIDENCIA_PARCIAL,
                fontes=candidato.fontes,
                citacoes=candidato.citacoes,
                metadados=self._metadados(andamento, candidato.tier),
            )
        else:
            saida = self._registrar(
                andamento,
                resposta_sem_evidencia(
                    consulta_interrompida=andamento.interrompida,
                    nome_provedor=self._configuracao.provedor.nome,
                ),
                SituacaoResposta.BASE_INSUFICIENTE,
                metadados=self._metadados(andamento, None),
            )
        logger.info(
            "Consulta %s sem evidência suficiente: fontes=%s duracao_s=%.2f",
            self._configuracao.provedor.nome,
            len(saida.resultados),
            perf_counter() - andamento.inicio,
        )
        return saida

    def _metadados(self, andamento: _Andamento, tier: str | None) -> MetadadosIA:
        return MetadadosIA(
            modelo=self._configuracao.provedor.modelo,
            prompt_version=self._configuracao.prompt_version,
            parametros=parametros_ia(
                self._configuracao.provedor,
                usou_evidencias_locais=andamento.usou_evidencias_locais,
                tier=tier,
            ),
        )

    def _registrar(
        self,
        andamento: _Andamento,
        resposta: str,
        situacao: SituacaoResposta,
        *,
        fontes: list[Fonte] | None = None,
        citacoes: list[str] | None = None,
        metadados: MetadadosIA | None = None,
    ) -> RealizarConsultaSaida:
        fontes = fontes or []
        citacoes = citacoes or []
        registro_id = self._historico.registrar(
            NovoRegistroConsulta(
                usuario_id=andamento.usuario_id,
                conversa_id=andamento.conversa_id,
                pergunta=andamento.pergunta,
                resposta=resposta,
                confianca=0.0,
                situacao=situacao.value,
                fontes=fontes,
                citacoes=citacoes,
                metadados=metadados,
            )
        )
        self._uow.commit()
        return RealizarConsultaSaida(
            id=registro_id,
            conversa_id=andamento.conversa_id,
            consulta=andamento.pergunta,
            resposta=resposta,
            confianca=0.0,
            confiavel=situacao == SituacaoResposta.EVIDENCIA_SUFICIENTE,
            situacao_resposta=situacao.value,
            citacoes_verificadas=citacoes,
            resultados=fontes,
        )
