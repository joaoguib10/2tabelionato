"""Regras da conversa extraídas do antigo consultar()."""

from app.consulta.domain.servicos.conversa import (
    MAX_HISTORICO_PROMPT,
    consulta_de_recuperacao,
    consulta_e_complexa,
    contexto_de_esclarecimento_pendente,
    deve_retomar_perguntas_anteriores,
    formatar_historico_conversa,
    formatar_historico_enviado,
    historico_com_esclarecimentos,
)
from app.consulta.domain.valores import MensagemHistorico, RegistroConversa

ESCLARECIMENTO = "ESCLARECIMENTO_NECESSARIO"


def test_historico_enviado_usa_as_dez_ultimas_mensagens_e_respeita_o_limite():
    mensagens = [MensagemHistorico("usuario", f"mensagem {i}") for i in range(12)]

    texto = formatar_historico_enviado(mensagens)

    assert texto.splitlines()[0] == "USUARIO: mensagem 2"
    assert len(formatar_historico_enviado([MensagemHistorico("u", "x" * 9000)])) == (
        MAX_HISTORICO_PROMPT
    )


def test_historico_da_conversa_fica_em_ordem_cronologica():
    recentes = [
        RegistroConversa("segunda", "resposta 2", "EVIDENCIA_PARCIAL"),
        RegistroConversa("primeira", "resposta 1", "EVIDENCIA_PARCIAL"),
    ]

    assert formatar_historico_conversa(recentes).splitlines() == [
        "USUARIO: primeira",
        "ASSISTENTE: resposta 1",
        "USUARIO: segunda",
        "ASSISTENTE: resposta 2",
    ]


def test_esclarecimento_pendente_reune_a_cadeia_de_respostas():
    recentes = [
        RegistroConversa("Escritura.", "É compra e venda ou doação?", ESCLARECIMENTO),
        RegistroConversa("Preciso de quê?", "Qual ato será lavrado?", ESCLARECIMENTO),
        RegistroConversa("Outra pergunta", "Resposta anterior", "EVIDENCIA_PARCIAL"),
    ]

    contexto = contexto_de_esclarecimento_pendente(recentes, "Doação.")

    assert contexto.pergunta_original == "Preciso de quê?"
    assert contexto.perguntas_respondidas == [
        "Qual ato será lavrado?",
        "É compra e venda ou doação?",
    ]
    assert "- Qual ato será lavrado?: resposta do usuário: Escritura." in (
        contexto.contexto_confirmado
    )
    assert contexto.consulta_recuperacao == "Preciso de quê?\nDoação."


def test_sem_esclarecimento_pendente_ou_com_pergunta_nova_nao_ha_contexto():
    pendente = [RegistroConversa("Preciso de quê?", "Qual ato?", ESCLARECIMENTO)]
    respondida = [RegistroConversa("Preciso de quê?", "Lista.", "EVIDENCIA_PARCIAL")]

    assert contexto_de_esclarecimento_pendente(respondida, "Doação.") is None
    assert contexto_de_esclarecimento_pendente(pendente, "E o prazo?") is None
    assert contexto_de_esclarecimento_pendente(pendente, "Outra pergunta: x") is None


def test_historico_recebe_os_esclarecimentos_confirmados():
    contexto = contexto_de_esclarecimento_pendente(
        [RegistroConversa("Preciso de quê?", "Qual ato?", ESCLARECIMENTO)], "Doação."
    )

    assert historico_com_esclarecimentos("H", None) == "H"
    assert historico_com_esclarecimentos("H", contexto).startswith(
        "H\n\nCONTEXTO JÁ ESCLARECIDO PELO USUÁRIO:\n- Qual ato?"
    )


def test_pergunta_curta_em_conversa_existente_retoma_as_anteriores():
    assert deve_retomar_perguntas_anteriores(
        "E o prazo?", "E o prazo?", conversa_existente=True, ha_esclarecimento=False
    )
    assert not deve_retomar_perguntas_anteriores(
        "E o prazo?", "E o prazo?", conversa_existente=False, ha_esclarecimento=False
    )
    assert not deve_retomar_perguntas_anteriores(
        "E o prazo?", "E o prazo?", conversa_existente=True, ha_esclarecimento=True
    )


def test_pergunta_com_tema_proprio_nao_herda_o_assunto_anterior():
    pergunta = "E o que precisa para a doação?"

    assert not deve_retomar_perguntas_anteriores(
        pergunta, pergunta, conversa_existente=True, ha_esclarecimento=False
    )


def test_consulta_de_recuperacao():
    assert (
        consulta_de_recuperacao(
            "E o prazo?",
            "",
            retomar_perguntas_anteriores=True,
            perguntas_anteriores_recentes=["segunda", "primeira"],
        )
        == "primeira\nsegunda\nE o prazo?"
    )
    assert (
        consulta_de_recuperacao(
            "E o prazo?",
            "HIST",
            retomar_perguntas_anteriores=True,
            perguntas_anteriores_recentes=[],
        )
        == "E o prazo?"
    )
    assert (
        consulta_de_recuperacao(
            "E o prazo?",
            "HIST",
            retomar_perguntas_anteriores=False,
            perguntas_anteriores_recentes=[],
        )
        == "E o prazo?\nHIST"
    )


def test_consulta_complexa_por_tamanho_ou_por_termo():
    assert consulta_e_complexa("Quais documentos levar?")
    assert consulta_e_complexa(" ".join(["palavra"] * 18))
    assert not consulta_e_complexa("Qual o prazo do registro?")
