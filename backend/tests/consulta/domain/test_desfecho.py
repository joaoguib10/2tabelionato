"""Composição das respostas parciais e insuficientes, sem nome de provedor fixo."""

from app.consulta.domain.servicos.desfecho import (
    AVISO_EVIDENCIA_PARCIAL,
    MENSAGEM_SEM_EVIDENCIA,
    aviso_interrupcao,
    mensagem_consulta_interrompida,
    mensagem_provedor_indisponivel,
    parametros_ia,
    resposta_parcial,
    resposta_sem_evidencia,
)
from tests.consulta.fakes import PROVEDOR_FICTICIO


def test_resposta_parcial_recebe_aviso_uma_unica_vez():
    com_aviso = resposta_parcial(
        "Trecho.", consulta_interrompida=False, nome_provedor="IA X"
    )

    assert com_aviso == f"Trecho.\n\n{AVISO_EVIDENCIA_PARCIAL}"
    assert (
        resposta_parcial(com_aviso, consulta_interrompida=False, nome_provedor="IA X")
        == com_aviso
    )


def test_resposta_parcial_interrompida_informa_a_interrupcao_com_o_provedor():
    texto = resposta_parcial(
        "Trecho.", consulta_interrompida=True, nome_provedor="IA X"
    )

    assert texto == f"Trecho.\n\n{aviso_interrupcao('IA X')}"
    assert "indisponibilidade do IA X" in texto
    assert (
        resposta_parcial(texto, consulta_interrompida=True, nome_provedor="IA X")
        == texto
    )


def test_mensagens_usam_o_nome_do_provedor():
    assert "pelo IA X não está disponível" in mensagem_provedor_indisponivel("IA X")
    assert resposta_sem_evidencia(
        consulta_interrompida=True, nome_provedor="IA X"
    ) == mensagem_consulta_interrompida("IA X")
    assert (
        resposta_sem_evidencia(consulta_interrompida=False, nome_provedor="IA X")
        == MENSAGEM_SEM_EVIDENCIA
    )


def test_parametros_ia_vem_da_descricao_do_provedor_e_omitem_tier_sem_evidencia():
    assert parametros_ia(
        PROVEDOR_FICTICIO, usou_evidencias_locais=True, tier="BASE_INSTITUCIONAL"
    ) == {
        "provedor": "IA Fictícia (síntese)",
        "tier": "BASE_INSTITUCIONAL",
        "metodo": "metodo_sintese_teste",
    }
    assert parametros_ia(
        PROVEDOR_FICTICIO, usou_evidencias_locais=False, tier=None
    ) == {
        "provedor": "IA Fictícia (arquivos)",
        "metodo": "nenhuma_evidencia_localmente_validada",
    }
