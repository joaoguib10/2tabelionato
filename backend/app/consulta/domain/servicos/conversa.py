"""Regras da conversa: histórico, esclarecimentos e consulta de recuperação.

Migrado de app/routers/consultation.py sem alteração de regra."""

import re
from collections.abc import Sequence

from app.consulta.domain.servicos.temas import (
    pergunta_continua_contexto,
    referencia_somente_a_parte_da_compra_venda,
    tema_explicito_consulta,
)
from app.consulta.domain.servicos.texto import PADRAO_FONTE, normalizar
from app.consulta.domain.valores import (
    ContextoEsclarecimento,
    MensagemHistorico,
    RegistroConversa,
    SituacaoResposta,
)

PADRAO_ESCLARECIMENTO = re.compile(
    r"^\s*\[ESCLARECIMENTO\]\s*(.+?)\s*$", re.IGNORECASE | re.DOTALL
)


MAX_HISTORICO_PROMPT = 6_000


MAX_CONSULTA_RECUPERACAO = 1_800


def extrair_pergunta_esclarecimento(texto: str) -> str | None:
    correspondencia = PADRAO_ESCLARECIMENTO.match(texto)
    if not correspondencia:
        return None
    pergunta = PADRAO_FONTE.sub("", correspondencia.group(1))
    pergunta = re.sub(r"\s+", " ", pergunta).strip()
    if (
        len(pergunta) < 10
        or len(pergunta) > 500
        or pergunta.count("?") != 1
        or not pergunta.endswith("?")
        or re.search(r"[.!]\s+\S", pergunta)
    ):
        return None
    return pergunta


def titulo_conversa(pergunta: str) -> str:
    titulo = re.sub(r"\s+", " ", pergunta).strip()
    return titulo if len(titulo) <= 150 else f"{titulo[:147].rstrip()}..."


def resposta_curta_a_esclarecimento(texto: str) -> bool:
    normalizado = normalizar(texto).strip()
    if not normalizado or "?" in texto or len(texto) > 350:
        return False
    if re.match(
        r"^(?:outra pergunta|mudando de assunto|agora outra coisa|"
        r"mudando o assunto|uma pergunta diferente)\b",
        normalizado,
    ):
        return False
    return len(re.findall(r"\b[\w]+\b", normalizado)) <= 40


def esclarecimento_ja_respondido(
    pergunta_nova: str,
    perguntas_respondidas: list[str],
) -> bool:
    termos_novos = {
        termo
        for termo in re.findall(r"\b[\w]+\b", normalizar(pergunta_nova))
        if len(termo) >= 3
    }
    if not termos_novos:
        return False
    for pergunta_anterior in perguntas_respondidas:
        termos_anteriores = {
            termo
            for termo in re.findall(r"\b[\w]+\b", normalizar(pergunta_anterior))
            if len(termo) >= 3
        }
        if not termos_anteriores:
            continue
        em_comum = len(termos_novos & termos_anteriores)
        if (
            em_comum >= 3
            and em_comum / min(len(termos_novos), len(termos_anteriores)) >= 0.72
        ):
            return True
    return False


QUANTIDADE_REGISTROS_CONVERSA = 12
QUANTIDADE_PERGUNTAS_ANTERIORES = 2
TERMOS_CONSULTA_COMPLEXA = (
    "checklist",
    "todos os documentos",
    "quais documentos",
    "documentos necessários",
    "documentos necessarios",
    "o que é necessário",
    "o que e necessario",
    "o que precisa",
    "compare",
    "diferença entre",
    "passo a passo",
    "análise completa",
    "analise completa",
)


def formatar_historico_enviado(mensagens: Sequence[MensagemHistorico]) -> str:
    """Histórico enviado pelo navegador em uma conversa ainda não registrada."""
    texto = "\n".join(
        f"{mensagem.papel.upper()}: {mensagem.conteudo}" for mensagem in mensagens[-10:]
    )
    return texto[-MAX_HISTORICO_PROMPT:]


def formatar_historico_conversa(registros_recentes: Sequence[RegistroConversa]) -> str:
    """Histórico de uma conversa registrada; recebe os registros do mais recente ao mais antigo."""
    mensagens = []
    for registro in reversed(registros_recentes):
        mensagens.extend(
            (
                f"USUARIO: {registro.pergunta}",
                f"ASSISTENTE: {registro.resposta}",
            )
        )
    return "\n".join(mensagens)[-MAX_HISTORICO_PROMPT:]


def contexto_de_esclarecimento_pendente(
    registros_recentes: Sequence[RegistroConversa],
    resposta_atual: str,
) -> ContextoEsclarecimento | None:
    """Retoma a pergunta original quando a última resposta foi um esclarecimento."""
    if not resposta_curta_a_esclarecimento(resposta_atual):
        return None
    if (
        not registros_recentes
        or registros_recentes[0].situacao != SituacaoResposta.ESCLARECIMENTO_NECESSARIO
    ):
        return None

    cadeia_reversa = []
    for registro in registros_recentes:
        if registro.situacao != SituacaoResposta.ESCLARECIMENTO_NECESSARIO:
            break
        cadeia_reversa.append(registro)
    cadeia = list(reversed(cadeia_reversa))
    pergunta_original = cadeia[0].pergunta.strip()

    respostas_por_pergunta: dict[str, tuple[str, str]] = {}
    for indice, registro in enumerate(cadeia):
        resposta = (
            cadeia[indice + 1].pergunta.strip()
            if indice + 1 < len(cadeia)
            else resposta_atual.strip()
        )
        pergunta_esclarecimento = registro.resposta.strip()
        respostas_por_pergunta[normalizar(pergunta_esclarecimento)] = (
            pergunta_esclarecimento,
            resposta,
        )

    confirmacoes = list(respostas_por_pergunta.values())
    contexto_confirmado = "\n".join(
        f"- {pergunta}: resposta do usuário: {resposta}"
        for pergunta, resposta in confirmacoes
    )
    consulta_recuperacao = "\n".join(
        item for item in (pergunta_original, resposta_atual.strip()) if item
    )
    pergunta_para_ia = (
        f"PERGUNTA ORIGINAL A RESPONDER:\n{pergunta_original}\n\n"
        f"ESCLARECIMENTOS JÁ RESPONDIDOS:\n{contexto_confirmado}\n\n"
        f"MENSAGEM ATUAL DO USUÁRIO: {resposta_atual.strip()}\n\n"
        "Responda agora à pergunta original, usando as respostas acima como fatos "
        "confirmados para delimitar o cenário. Não repita nenhuma pergunta de "
        "esclarecimento já respondida. Só peça outro esclarecimento se faltar uma "
        "variável material diferente, que ainda possa mudar a resposta."
    )
    return ContextoEsclarecimento(
        pergunta_original=pergunta_original,
        consulta_recuperacao=consulta_recuperacao,
        pergunta_para_ia=pergunta_para_ia,
        perguntas_respondidas=[pergunta for pergunta, _ in confirmacoes],
        contexto_confirmado=contexto_confirmado,
    )


def historico_com_esclarecimentos(
    historico: str, contexto: ContextoEsclarecimento | None
) -> str:
    if contexto is None:
        return historico
    return (
        f"{historico}\n\nCONTEXTO JÁ ESCLARECIDO PELO USUÁRIO:\n"
        f"{contexto.contexto_confirmado}"
    )[-MAX_HISTORICO_PROMPT:]


def _quantidade_termos(texto: str) -> int:
    return len(re.findall(r"\b[\w]+\b", texto))


def consulta_e_complexa(pergunta_recuperacao: str) -> bool:
    """Perguntas longas ou de checklist recebem mais trechos de evidência."""
    normalizada = pergunta_recuperacao.casefold()
    return _quantidade_termos(pergunta_recuperacao) >= 18 or any(
        termo in normalizada for termo in TERMOS_CONSULTA_COMPLEXA
    )


def deve_retomar_perguntas_anteriores(
    pergunta: str,
    pergunta_recuperacao: str,
    *,
    conversa_existente: bool,
    ha_esclarecimento: bool,
) -> bool:
    """Pergunta curta ou anafórica numa conversa existente herda as perguntas anteriores."""
    if not conversa_existente or ha_esclarecimento:
        return False
    so_parte_da_compra_venda = referencia_somente_a_parte_da_compra_venda(pergunta)
    if tema_explicito_consulta(pergunta) and not so_parte_da_compra_venda:
        return False
    return (
        _quantidade_termos(pergunta_recuperacao) < 5
        or pergunta_continua_contexto(pergunta)
        or so_parte_da_compra_venda
    )


def consulta_de_recuperacao(
    pergunta_recuperacao: str,
    historico: str,
    *,
    retomar_perguntas_anteriores: bool,
    perguntas_anteriores_recentes: Sequence[str],
) -> str:
    """Texto usado na busca local; recebe as perguntas anteriores da mais recente à mais antiga."""
    if retomar_perguntas_anteriores:
        if not perguntas_anteriores_recentes:
            return pergunta_recuperacao
        return "\n".join(
            [*reversed(perguntas_anteriores_recentes), pergunta_recuperacao]
        )[-MAX_CONSULTA_RECUPERACAO:]
    if historico and _quantidade_termos(pergunta_recuperacao) < 5:
        return f"{pergunta_recuperacao}\n{historico}"
    return pergunta_recuperacao


def pergunta_sem_repetir_esclarecimento(
    pergunta_para_ia: str, esclarecimento: str
) -> str:
    """Nova instrução quando o provedor repete um esclarecimento já respondido."""
    return (
        f"{pergunta_para_ia}\n\nO usuário já respondeu ao esclarecimento "
        f"'{esclarecimento}'. Não repita essa pergunta. Responda à "
        "pergunta original usando as fontes e o cenário confirmado; se a fonte "
        "não permitir concluir, diga exatamente qual ponto não foi confirmado."
    )
