"""Regras de texto da Consulta (migrado de tests/test_consultation.py)."""

from app.consulta.domain.servicos.texto import resposta_direta_em_portugues


def test_resposta_final_em_portugues_e_direta_passa_pelo_filtro():
    assert resposta_direta_em_portugues(
        "Pode lavrar a ata quando os fatos forem comprovados. Não invente requisitos."
    )


def test_resposta_em_ingles_nao_passa_pelo_filtro():
    assert not resposta_direta_em_portugues(
        "The documents should be provided before the notarial deed is signed."
    )
