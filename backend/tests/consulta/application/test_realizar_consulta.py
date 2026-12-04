"""Caso de uso RealizarConsulta com fakes das portas."""

import uuid

import pytest
from app.consulta.application.dtos import RealizarConsultaEntrada
from app.consulta.domain.entidades import Conversa
from app.consulta.domain.erros import ConversaNaoEncontrada
from app.consulta.domain.servicos.desfecho import (
    AVISO_EVIDENCIA_PARCIAL,
    MENSAGEM_PERGUNTA_COM_DADOS_PESSOAIS,
    MENSAGEM_SEM_EVIDENCIA,
    mensagem_consulta_interrompida,
    mensagem_provedor_indisponivel,
)
from app.consulta.domain.valores import RegistroConversa, RespostaProvedor
from tests.consulta.fakes import (
    FONTE_ID,
    RESPOSTA_CITADA,
    Cenario,
    ConversasEmMemoria,
    HistoricoEmMemoria,
    fonte_ficticia,
)

USUARIO_ID = uuid.uuid4()
PERGUNTA = "Precisa conferir a matrícula na compra e venda?"


def entrada(consulta: str = PERGUNTA, **extras) -> RealizarConsultaEntrada:
    return RealizarConsultaEntrada(usuario_id=USUARIO_ID, consulta=consulta, **extras)


def resposta_citada() -> RespostaProvedor:
    return RespostaProvedor(texto=RESPOSTA_CITADA, fontes=[fonte_ficticia()])


def test_pergunta_com_dado_pessoal_e_recusada_sem_chamar_o_provedor():
    cenario = Cenario()

    saida = cenario.caso_de_uso().executar(entrada("Confira o CPF 123.456.789-00."))

    assert saida.resposta == MENSAGEM_PERGUNTA_COM_DADOS_PESSOAIS
    assert saida.situacao_resposta == "BASE_INSUFICIENTE"
    assert cenario.provedor.chamadas == []
    assert cenario.busca.consultas == []
    assert cenario.historico.registrados[0].metadados is None
    assert cenario.uow.commits == 1


def test_provedor_indisponivel_registra_base_insuficiente_sem_buscar():
    cenario = Cenario()
    cenario.provedor.disponivel_ = False

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.resposta == mensagem_provedor_indisponivel("IA Fictícia")
    assert saida.confiavel is False
    assert cenario.busca.consultas == []


def test_resposta_com_citacao_validada_e_confiavel_e_registrada():
    cenario = Cenario()
    cenario.busca.fontes = [fonte_ficticia()]
    cenario.provedor.respostas = [resposta_citada()]

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.situacao_resposta == "EVIDENCIA_SUFFICIENTE"
    assert saida.confiavel is True
    assert saida.citacoes_verificadas == [FONTE_ID]
    assert [fonte["fonte_id"] for fonte in saida.resultados] == [FONTE_ID]
    assert "Fundamentação:" in saida.resposta
    registro = cenario.historico.registrados[0]
    assert registro.metadados.modelo == "modelo-teste"
    assert registro.metadados.parametros == {
        "provedor": "IA Fictícia (síntese)",
        "tier": "BASE_INSTITUCIONAL",
        "metodo": "metodo_sintese_teste",
    }
    assert cenario.uow.commits == 1


def test_com_evidencia_local_usa_sintese_e_sem_ela_usa_file_search():
    com_evidencia = Cenario()
    com_evidencia.busca.fontes = [fonte_ficticia()]
    com_evidencia.caso_de_uso().executar(entrada())

    sem_evidencia = Cenario()
    sem_evidencia.caso_de_uso().executar(entrada())

    assert [tipo for tipo, _ in com_evidencia.provedor.chamadas] == ["sintese"]
    assert [tipo for tipo, _ in sem_evidencia.provedor.chamadas] == [
        "arquivos:BASE_INSTITUCIONAL"
    ]


def test_pergunta_complexa_recupera_mais_trechos():
    cenario = Cenario()

    cenario.caso_de_uso().executar(entrada("Quais documentos são necessários?"))

    assert cenario.busca.consultas[0][1] == 8


def test_sem_resposta_do_provedor_registra_base_insuficiente_sem_tier():
    cenario = Cenario()

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.resposta == MENSAGEM_SEM_EVIDENCIA
    assert saida.resultados == []
    assert cenario.historico.registrados[0].metadados.parametros == {
        "provedor": "IA Fictícia (arquivos)",
        "metodo": "nenhuma_evidencia_localmente_validada",
    }


def test_resposta_sem_citacao_valida_nao_e_exibida():
    cenario = Cenario()
    cenario.provedor.respostas = [
        RespostaProvedor(texto="O prazo é de dez anos.", fontes=[fonte_ficticia()])
    ]

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.situacao_resposta == "BASE_INSUFICIENTE"
    assert "dez anos" not in saida.resposta


def test_resposta_em_ingles_e_descartada():
    cenario = Cenario()
    cenario.provedor.respostas = [
        RespostaProvedor(
            texto="The document must be checked because it is required.",
            fontes=[fonte_ficticia()],
        )
    ]

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.situacao_resposta == "BASE_INSUFICIENTE"


def test_falha_do_provedor_interrompe_sem_gerar_resposta_local():
    cenario = Cenario()
    cenario.provedor.falhar = True

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.resposta == mensagem_consulta_interrompida("IA Fictícia")
    assert saida.situacao_resposta == "BASE_INSUFICIENTE"


def test_afirmacao_sem_apoio_e_cortada_e_resposta_vira_evidencia_parcial():
    cenario = Cenario()
    texto = (
        f"{RESPOSTA_CITADA} O prazo para registro da escritura é de trinta dias "
        f"corridos [{FONTE_ID}]."
    )
    cenario.provedor.respostas = [
        RespostaProvedor(texto=texto, fontes=[fonte_ficticia()])
    ]

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.situacao_resposta == "EVIDENCIA_PARCIAL"
    assert saida.confiavel is False
    assert saida.citacoes_verificadas == [FONTE_ID]
    assert "trinta dias" not in saida.resposta
    # O aviso de parcialidade do validador já existe; não é duplicado.
    assert AVISO_EVIDENCIA_PARCIAL not in saida.resposta


def test_pedido_de_esclarecimento_e_registrado_sem_fontes():
    cenario = Cenario()
    cenario.provedor.respostas = [
        RespostaProvedor(
            texto="[ESCLARECIMENTO] O imóvel é urbano ou rural?", fontes=[]
        )
    ]

    saida = cenario.caso_de_uso().executar(entrada())

    assert saida.situacao_resposta == "ESCLARECIMENTO_NECESSARIO"
    assert saida.resposta == "O imóvel é urbano ou rural?"
    assert saida.resultados == []


def test_resposta_ao_esclarecimento_retoma_a_pergunta_original():
    conversa = Conversa(id=uuid.uuid4(), usuario_id=USUARIO_ID, titulo="Compra")
    cenario = Cenario(
        conversas=ConversasEmMemoria(conversa),
        historico=HistoricoEmMemoria(
            [
                RegistroConversa(
                    pergunta=PERGUNTA,
                    resposta="O imóvel é urbano ou rural?",
                    situacao="ESCLARECIMENTO_NECESSARIO",
                )
            ]
        ),
    )

    cenario.caso_de_uso().executar(entrada("Urbano.", conversa_id=conversa.id))

    pergunta_enviada = cenario.provedor.chamadas[0][1]
    assert pergunta_enviada.startswith(f"PERGUNTA ORIGINAL A RESPONDER:\n{PERGUNTA}")
    assert "O imóvel é urbano ou rural?: resposta do usuário: Urbano." in (
        pergunta_enviada
    )


def test_esclarecimento_repetido_gera_nova_tentativa_sem_repetir():
    conversa = Conversa(id=uuid.uuid4(), usuario_id=USUARIO_ID, titulo="Compra")
    esclarecimento = "O imóvel objeto da compra é urbano ou rural?"
    cenario = Cenario(
        conversas=ConversasEmMemoria(conversa),
        historico=HistoricoEmMemoria(
            [RegistroConversa(PERGUNTA, esclarecimento, "ESCLARECIMENTO_NECESSARIO")]
        ),
    )
    cenario.provedor.respostas = [
        RespostaProvedor(texto=f"[ESCLARECIMENTO] {esclarecimento}", fontes=[]),
        resposta_citada(),
    ]

    saida = cenario.caso_de_uso().executar(entrada("Urbano.", conversa_id=conversa.id))

    assert len(cenario.provedor.chamadas) == 2
    assert "Não repita essa pergunta" in cenario.provedor.chamadas[1][1]
    assert saida.situacao_resposta != "ESCLARECIMENTO_NECESSARIO"


def test_historico_com_dado_pessoal_nao_e_enviado_ao_provedor():
    conversa = Conversa(id=uuid.uuid4(), usuario_id=USUARIO_ID, titulo="Compra")
    cenario = Cenario(
        conversas=ConversasEmMemoria(conversa),
        historico=HistoricoEmMemoria(
            [RegistroConversa("Meu CPF é 123", "Não posso usar.", "BASE_INSUFICIENTE")]
        ),
    )

    cenario.caso_de_uso().executar(entrada(conversa_id=conversa.id))

    assert all("CPF" not in pergunta for _, pergunta in cenario.provedor.chamadas)


def test_conversa_de_outro_usuario_nao_e_encontrada():
    conversa = Conversa(id=uuid.uuid4(), usuario_id=uuid.uuid4(), titulo="Alheia")
    cenario = Cenario(conversas=ConversasEmMemoria(conversa))

    with pytest.raises(ConversaNaoEncontrada):
        cenario.caso_de_uso().executar(entrada(conversa_id=conversa.id))
    assert cenario.historico.registrados == []


def test_continuar_conversa_arquivada_a_retoma():
    conversa = Conversa(
        id=uuid.uuid4(), usuario_id=USUARIO_ID, titulo="Antiga", arquivada=True
    )
    cenario = Cenario(conversas=ConversasEmMemoria(conversa))

    saida = cenario.caso_de_uso().executar(entrada(conversa_id=conversa.id))

    assert saida.conversa_id == conversa.id
    assert cenario.conversas.salvas == [conversa]
    assert conversa.arquivada is False


def test_nova_conversa_recebe_titulo_da_pergunta():
    cenario = Cenario()

    saida = cenario.caso_de_uso().executar(entrada(f"  {PERGUNTA}  "))

    assert cenario.conversas.conversas[saida.conversa_id].titulo == PERGUNTA
    assert saida.consulta == PERGUNTA
