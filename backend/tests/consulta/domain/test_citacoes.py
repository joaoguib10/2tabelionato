"""Regras de citacoes da Consulta (migrado de tests/test_consultation.py)."""

from app.consulta.domain.servicos.citacoes import (
    citacao_tem_apoio,
    formatar_afirmacoes_parciais,
    formatar_fundamentacao,
    garantir_citacoes,
)

FONTE_ID = "FONTE-11111111-1111-1111-1111-111111111111"


def test_resposta_parcial_reune_itens_de_lista_sem_fragmentar_a_frase():
    resposta = formatar_afirmacoes_parciais(
        [
            ("A ata notarial conterá: local, data e hora do fato", FONTE_ID),
            ("nome e qualificação do solicitante", FONTE_ID),
            ("narração circunstanciada dos fatos", FONTE_ID),
            ("Pode ser eletrônica", FONTE_ID),
        ],
        {
            FONTE_ID: {
                "documento": "Código de Normas",
                "artigo": "Art. 1.252",
                "conteudo": "A ata notarial conterá local, data e hora do fato.",
            }
        },
    )
    assert "fato; nome e qualificação do solicitante; narração" in resposta
    assert "fato. nome" not in resposta


def test_resposta_parcial_tambem_reune_itens_sem_dois_pontos():
    resposta = formatar_afirmacoes_parciais(
        [
            ("A ata notarial conterá local, data e hora do fato", FONTE_ID),
            ("nome e qualificação do solicitante", FONTE_ID),
        ],
        {
            FONTE_ID: {
                "documento": "Código de Normas",
                "artigo": "Art. 1.252",
                "conteudo": "A ata notarial conterá local, data e hora do fato.",
            }
        },
    )
    assert "fato; nome e qualificação" in resposta


def test_citacao_com_numero_conflitante_nao_e_validada():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Norma controlada",
            "pagina": 1,
            "localizacao": "Página 1",
            "artigo": "Art. 10",
            "conteudo": "A certidão deve ter sido emitida há no máximo 90 dias.",
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        f"A certidão possui validade de 30 dias. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == []
    assert situacao == "BASE_INSUFICIENTE"
    assert "Norma controlada" not in resposta


def test_citacao_com_apenas_um_termo_generico_nao_e_validada():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Norma controlada",
            "pagina": 1,
            "localizacao": "Página 1",
            "artigo": "Art. 10",
            "conteudo": "A certidão deve ser apresentada no prazo regulamentar.",
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        f"A certidão autoriza alienação sem representação. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == []
    assert situacao == "BASE_INSUFICIENTE"
    assert "evidência direta suficiente" in resposta


def test_citacao_nao_generaliza_regra_de_procedimento_especifico():
    fonte = {
        "conteudo": (
            "No procedimento de adjudicação compulsória extrajudicial, o "
            "requerimento inicial será instruído por ata notarial e pelo "
            "instrumento do ato ou negócio jurídico que funda o pedido."
        )
    }

    assert not citacao_tem_apoio(
        "Para toda cessão, é necessário apresentar ata notarial e o instrumento "
        "do negócio jurídico.",
        fonte,
    )
    assert citacao_tem_apoio(
        "No procedimento de adjudicação compulsória extrajudicial, o requerimento "
        "inicial deve ser instruído por ata notarial e pelo instrumento do negócio.",
        fonte,
    )


def test_afirmacao_sem_fonte_nao_e_exibida_como_resposta_parcial():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Norma controlada",
            "pagina": 1,
            "localizacao": "Página 1",
            "artigo": "Art. 10",
            "conteudo": "A certidão possui validade de 90 dias.",
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        "A autorização judicial é dispensada. "
        f"A certidão possui validade de 90 dias. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_PARCIAL"
    assert "autorização judicial é dispensada" not in resposta
    assert "validade de 90 dias" in resposta


def test_citacao_com_negacao_contraditoria_nao_e_validada():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Norma controlada",
            "pagina": 1,
            "localizacao": "Página 1",
            "artigo": "Art. 10",
            "conteudo": "A autorização judicial é necessária para o ato.",
        }
    ]

    _, citacoes, situacao = garantir_citacoes(
        f"A autorização judicial não é necessária para o ato. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == []
    assert situacao == "BASE_INSUFICIENTE"


def test_citacao_valida_regra_positiva_com_negacao_em_paragrafo_vizinho():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 315,
            "localizacao": "Capítulo V, Seção I",
            "artigo": "Art. 1.252",
            "conteudo": (
                "Art. 1.252. A ata notarial conterá: I – local, data e hora do fato; "
                "II – nome e qualificação do solicitante; III – narração circunstanciada "
                "dos fatos; IV – declaração de haver sido lida ao solicitante; V – "
                "assinatura do solicitante ou certificação da solicitação; VI – sinal "
                "público. § 1º O conteúdo pode versar sobre quaisquer ocorrências, "
                "não apenas vistorias em objetos e lugares."
            ),
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        f"A ata notarial conterá o local, a data e a hora do fato. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_SUFFICIENTE"
    assert "Fundamentação: Código de Normas, Art. 1.252." in resposta
    assert resposta.count("1.252") == 1


def test_referencias_sao_reunidas_ao_final_sem_citacao_no_corpo():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 261,
            "localizacao": "Página 261",
            "artigo": None,
            "conteudo": (
                "A qualificação e o endereço do requerente e do requerido seguem "
                "o art. 287."
            ),
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        f"Conforme art. 287, devem constar a qualificação e o endereço do "
        f"requerente e do requerido. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_SUFFICIENTE"
    assert "art. 287" not in resposta.casefold()
    assert resposta.endswith("Fundamentação: Código de Normas, página 261.")


def test_fundamentacao_agrupa_artigos_e_paginas_do_mesmo_documento():
    fontes = {
        FONTE_ID: {
            "documento": "Código de Normas",
            "artigo": "Art. 1.214",
            "pagina": 306,
            "localizacao": "Página 306",
        },
        "FONTE-22222222-2222-2222-2222-222222222222": {
            "documento": "Código de Normas",
            "artigo": "Art. 1.213",
            "pagina": 306,
            "localizacao": "Página 306",
        },
        "FONTE-33333333-3333-3333-3333-333333333333": {
            "documento": "Código de Normas",
            "artigo": None,
            "pagina": 261,
            "localizacao": "Página 261",
        },
    }

    resposta = formatar_fundamentacao(list(fontes), fontes)

    assert resposta == (
        "Fundamentação: Código de Normas, arts. 1.214 e 1.213, página 261."
    )


def test_citacoes_em_frases_sequenciais_no_mesmo_paragrafo_validam_cobertura():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 315,
            "localizacao": "Capítulo V, Seção I",
            "artigo": "Art. 1.252",
            "conteudo": (
                "A ata notarial conterá o local e a data do fato. "
                "A ata notarial conterá o nome e a qualificação do solicitante."
            ),
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        "A ata notarial conterá o local e a data do fato. "
        f"[{FONTE_ID}] A ata notarial conterá o nome e a qualificação do solicitante. "
        f"[{FONTE_ID}]",
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_SUFFICIENTE"
    assert "Fundamentação: Código de Normas, Art. 1.252." in resposta
    assert resposta.count("1.252") == 1


def test_consulta_preserva_apenas_afirmacoes_citadas_e_apoiadas_em_resposta_parcial():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 315,
            "localizacao": "Capítulo V, Seção I",
            "artigo": "Art. 1.252",
            "conteudo": "A ata notarial conterá local, data e hora do fato.",
        }
    ]
    resposta_modelo = (
        "Elementos aplicáveis:\n"
        f"A ata notarial conterá local, data e hora do fato. [{FONTE_ID}]\n\n"
        f"É obrigatório apresentar RG e comprovante de endereço. [{FONTE_ID}]"
    )

    resposta, citacoes, situacao = garantir_citacoes(
        resposta_modelo,
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_PARCIAL"
    assert "local, data e hora do fato" in resposta
    assert "obrigatório apresentar RG" not in resposta
    assert "[FONTE-" not in resposta
    assert "Fundamentação: Código de Normas, Art. 1.252." in resposta
    assert "não confirma um checklist completo" in resposta
    assert resposta.count("1.252") == 1
    assert not resposta.lstrip().startswith("-")


def test_citacao_nao_confunde_negacao_em_clausula_nao_relacionada():
    fonte = {
        "fonte_id": FONTE_ID,
        "documento": "Norma controlada",
        "pagina": 1,
        "localizacao": "Art. 1",
        "artigo": "Art. 1",
        "conteudo": (
            "A autorização judicial é necessária para a venda. A certidão não "
            "dispensa a identificação das partes."
        ),
    }

    assert citacao_tem_apoio("A autorização judicial é necessária para a venda.", fonte)


def test_citacao_nao_valida_checklist_nao_presente_no_artigo_de_ata():
    fonte = {
        "fonte_id": FONTE_ID,
        "documento": "Código de Normas",
        "pagina": 315,
        "localizacao": "Capítulo V, Seção I",
        "artigo": "Art. 1.252",
        "conteudo": (
            "Art. 1.252. A ata notarial conterá local, data e hora do fato, "
            "nome e qualificação do solicitante e narração circunstanciada dos fatos."
        ),
    }

    assert not citacao_tem_apoio(
        "Para solicitar ata notarial, apresente RG, CPF e comprovante de endereço.",
        fonte,
    )


def test_citacao_valida_artigo_com_numero_decimal_sem_fragmentar_a_afirmacao():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 320,
            "localizacao": "Página 320",
            "artigo": "Art. 1.277",
            "conteudo": (
                "Art. 1.277. Para a abertura da ficha padrão, é obrigatória a "
                "apresentação do original de documento de identificação com foto, "
                "sendo admitidos: cédula de identidade; passaporte; carteira nacional "
                "de habilitação; carteira de identidade militar."
            ),
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        "Para a abertura da ficha-padrão, o art. 1.277 admite cédula de identidade, "
        f"passaporte, carteira nacional de habilitação e identidade militar. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_SUFFICIENTE"
    assert "Código de Normas, Art. 1.277" in resposta


def test_citacao_ao_final_da_lista_cobre_apenas_itens_apoiados_pela_mesma_fonte():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 320,
            "localizacao": "Página 320",
            "artigo": "Art. 1.277",
            "conteudo": (
                "Para ficha padrão, são admitidos cédula de identidade e passaporte."
            ),
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        "Para a ficha padrão, são admitidos cédula de identidade e passaporte. "
        f"[{FONTE_ID}]",
        resultados,
    )

    assert citacoes == [FONTE_ID]
    assert situacao == "EVIDENCIA_SUFFICIENTE"
    assert "Art. 1.277" in resposta


def test_citacao_ao_final_da_lista_nao_cobre_item_sem_apoio_na_fonte():
    resultados = [
        {
            "fonte_id": FONTE_ID,
            "documento": "Código de Normas",
            "pagina": 320,
            "localizacao": "Página 320",
            "artigo": "Art. 1.277",
            "conteudo": "Para ficha padrão, são admitidos cédula de identidade e passaporte.",
        }
    ]

    resposta, citacoes, situacao = garantir_citacoes(
        "Para a ficha padrão, são admitidos cédula de identidade, passaporte e "
        f"certidão de nascimento. [{FONTE_ID}]",
        resultados,
    )

    assert citacoes == []
    assert situacao == "BASE_INSUFICIENTE"
    assert "evidência direta suficiente" in resposta
