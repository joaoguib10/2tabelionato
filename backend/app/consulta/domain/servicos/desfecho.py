"""Textos e composição das respostas que não vêm de uma síntese completa."""

import re

from app.consulta.domain.valores import DescricaoProvedor

MENSAGEM_PERGUNTA_COM_DADOS_PESSOAIS = (
    "Por segurança, esta Consulta externa aceita perguntas gerais, sem "
    "nomes, dados pessoais ou informações de processos. Reformule a dúvida "
    "sem identificadores ou encaminhe-a ao ADMIN para revisão."
)
MENSAGEM_SEM_EVIDENCIA = (
    "Não encontrei evidência suficiente nas fontes institucionais aprovadas e "
    "liberadas para confirmar essa resposta. Não vou completar a orientação "
    "por suposição. Encaminhe a pergunta ao ADMIN ou solicite uma revisão "
    "humana. Se esperava um documento específico, peça ao ADMIN para conferir "
    "se ele foi aprovado, liberado e sincronizado para a Consulta."
)
AVISO_LISTA_POSSIVELMENTE_INCOMPLETA = (
    "A fonte recuperada não permitiu confirmar que a lista de requisitos está completa."
)
AVISO_EVIDENCIA_PARCIAL = (
    "A evidência disponível é parcial. "
    "Para uma orientação conclusiva, encaminhe-a ao ADMIN ou solicite uma revisão humana."
)
PADRAO_AVISO_PARCIAL_EXISTENTE = re.compile(
    r"(?i)(base confirma os trechos|base permite confirmar apenas|"
    r"não confirma um checklist completo|fonte recuperada não permitiu confirmar|"
    r"evidência disponível é parcial)"
)


def marcar_lista_possivelmente_incompleta(resposta: str) -> str:
    return f"{resposta.rstrip()}\n\n{AVISO_LISTA_POSSIVELMENTE_INCOMPLETA}"


def mensagem_provedor_indisponivel(nome_provedor: str) -> str:
    return (
        f"A Consulta pelo {nome_provedor} não está disponível no servidor neste momento. "
        "Peça ao ADMIN para verificar a configuração do serviço. Nenhuma "
        "resposta foi gerada por um modelo local."
    )


def mensagem_consulta_interrompida(nome_provedor: str) -> str:
    return (
        f"Não foi possível concluir a consulta ao {nome_provedor} neste momento. Nenhuma "
        "resposta local foi gerada. Tente novamente mais tarde ou peça ao "
        "ADMIN para verificar o serviço."
    )


def aviso_interrupcao(nome_provedor: str) -> str:
    return (
        "A consulta às demais fontes foi interrompida por indisponibilidade "
        f"do {nome_provedor}."
    )


def resposta_parcial(
    resposta: str, *, consulta_interrompida: bool, nome_provedor: str
) -> str:
    """Acrescenta o aviso de evidência parcial sem duplicar um aviso já presente."""
    if consulta_interrompida:
        aviso = aviso_interrupcao(nome_provedor)
        if aviso in resposta:
            return resposta
        return f"{resposta.rstrip()}\n\n{aviso}"
    if PADRAO_AVISO_PARCIAL_EXISTENTE.search(resposta):
        return resposta
    return f"{resposta.rstrip()}\n\n{AVISO_EVIDENCIA_PARCIAL}"


def resposta_sem_evidencia(*, consulta_interrompida: bool, nome_provedor: str) -> str:
    if consulta_interrompida:
        return mensagem_consulta_interrompida(nome_provedor)
    return MENSAGEM_SEM_EVIDENCIA


def parametros_ia(
    provedor: DescricaoProvedor, *, usou_evidencias_locais: bool, tier: str | None
) -> dict[str, str | None]:
    """Parâmetros registrados no histórico; sem tier quando nenhuma evidência foi validada."""
    nome = (
        provedor.provedor_sintese
        if usou_evidencias_locais
        else provedor.provedor_arquivos
    )
    metodo = (
        provedor.metodo_sintese if usou_evidencias_locais else provedor.metodo_arquivos
    )
    if tier is not None:
        return {"provedor": nome, "tier": tier, "metodo": metodo}
    metodo_sem_evidencia = (
        f"{metodo}_sem_evidencia_validada"
        if usou_evidencias_locais
        else "nenhuma_evidencia_localmente_validada"
    )
    return {"provedor": nome, "metodo": metodo_sem_evidencia}
