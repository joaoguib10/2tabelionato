"""Tradução do JSON do Gemini para citações neutras."""

from app.consulta.infrastructure.ia.gemini.tradutor import texto_e_citacoes


def test_extrai_texto_e_so_citacoes_de_arquivo_na_ordem():
    dados = {
        "output_text": "  Resposta final.  ",
        "steps": [
            {"type": "thought", "content": [{"type": "text", "annotations": []}]},
            {
                "type": "model_output",
                "content": [
                    {
                        "type": "text",
                        "text": "ignorado",
                        "annotations": [
                            {
                                "type": "file_citation",
                                "file_name": "f1",
                                "source": " a ",
                            },
                            {"type": "url_citation", "url": "https://x"},
                            {
                                "type": "file_citation",
                                "document_uri": "d2",
                                "source": "b",
                            },
                        ],
                    }
                ],
            },
        ],
    }

    texto, citacoes = texto_e_citacoes(dados)

    assert texto == "Resposta final."
    assert [(c.arquivo, c.documento_uri, c.trecho) for c in citacoes] == [
        ("f1", "", "a"),
        ("", "d2", "b"),
    ]
    assert all(c.texto_resposta == "Resposta final." for c in citacoes)


def test_sem_output_text_usa_o_primeiro_bloco_de_texto():
    dados = {
        "steps": [
            {
                "type": "model_output",
                "content": [{"type": "text", "text": " Do bloco. ", "annotations": []}],
            }
        ]
    }

    assert texto_e_citacoes(dados) == ("Do bloco.", [])
