"""Guarda de privacidade: o que pode sair da VM para o provedor."""

import pytest
from app.consulta.domain.servicos.privacidade import consulta_publica_segura


@pytest.mark.parametrize(
    "texto",
    [
        "Precisa conferir a matrícula na compra e venda?",
        "A matrícula precisa estar atualizada?",
        "Código Civil e Código de Normas sobre união estável",
        "Quais documentos são necessários para inventário extrajudicial?",
    ],
)
def test_perguntas_gerais_sao_seguras(texto):
    assert consulta_publica_segura(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Confira o CPF 123.456.789-00.",
        "Meu caso concreto de doação",
        "matrícula nº 12345 do imóvel",
        "João Silva vendeu o imóvel",
        "contato: ana@exemplo.com",
        "outorgante: fulano",
        "",
        "x" * 1801,
    ],
)
def test_texto_com_identificador_ou_caso_concreto_nao_sai(texto):
    assert not consulta_publica_segura(texto)


def test_nome_com_particula_minuscula_ainda_passa_pela_guarda():
    """Lacuna conhecida, herdada do fluxo atual: 'da', 'de', 'dos' quebram o padrão
    de nome próprio. Este teste registra o comportamento; corrigir é decisão à parte."""
    assert consulta_publica_segura("João da Silva vendeu o imóvel")
