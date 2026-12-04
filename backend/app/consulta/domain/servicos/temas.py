"""Identificação do tema jurídico e do tipo de pergunta.

Migrado de app/routers/consultation.py sem alteração de regra."""

import re

from app.consulta.domain.servicos.texto import normalizar

TEMAS_EXPLICITOS_CONSULTA = {
    "DOACAO": (
        r"\bdoa\w*\b",
        r"\bdoador\w*\b",
        r"\bdonatari\w*\b",
        r"\bliberalidade\b",
    ),
    "ATA_NOTARIAL": (r"\bata\s+notarial\b", r"\bnotarial\b"),
    "CESSAO": (r"\bcess\w*\b", r"\bcedente\b", r"\bcessionari\w*\b"),
    "COMPRA_VENDA": (
        r"\bcompra\b",
        r"\bvenda\b",
        r"\bcomprador\w*\b",
        r"\bvendedor\w*\b",
        r"\balienante\w*\b",
        r"\badquirente\w*\b",
    ),
    "INVENTARIO": (
        r"\binventari\w*\b",
        r"\bpartilh\w*\b",
        r"\binventariante\b",
    ),
}


PADRAO_PERGUNTA_GERAL_REQUISITOS = re.compile(
    r"\b(?:o que (?:se )?(?:precisa|preciso|e necessario|seria necessario)|"
    r"quais? (?:sao )?(?:os )?(?:documentos|requisitos)|"
    r"documentos? necessarios|documentacao necessaria|requisitos? gerais|checklist|"
    r"lista de documentos|"
    r"como (?:fazer|lavrar|formalizar))\b"
)


def tema_explicito_consulta(pergunta: str) -> str | None:
    normalizada = normalizar(pergunta)
    temas = [
        tema
        for tema, padroes in TEMAS_EXPLICITOS_CONSULTA.items()
        if any(re.search(padrao, normalizada) for padrao in padroes)
    ]
    return temas[0] if len(temas) == 1 else None


def pergunta_pede_requisitos_gerais(pergunta: str) -> bool:
    return bool(PADRAO_PERGUNTA_GERAL_REQUISITOS.search(normalizar(pergunta)))


def referencia_somente_a_parte_da_compra_venda(pergunta: str) -> bool:
    normalizada = normalizar(pergunta)
    return bool(
        tema_explicito_consulta(normalizada) == "COMPRA_VENDA"
        and re.search(
            r"\b(?:comprador\w*|vendedor\w*|adquirente\w*|alienante\w*)\b",
            normalizada,
        )
        and not re.search(r"\b(?:compra|venda)\b", normalizada)
    )


def pergunta_continua_contexto(pergunta: str) -> bool:
    normalizada = normalizar(pergunta).strip()
    # Só referências anafóricas inequívocas carregam a pergunta anterior.
    # "E o que precisa para um testamento?" nomeia um assunto novo, mesmo
    # que o ato ainda não esteja cadastrado em um vocabulário de temas.
    if tema_explicito_consulta(
        normalizada
    ) and not referencia_somente_a_parte_da_compra_venda(normalizada):
        return False
    return bool(
        re.match(
            r"^(?:e\s+(?:quanto|nesse|nessa|nisso|isso|ele|ela|"
            r"a|o|as|os|da|do|das|dos|um|uma|esse|essa|esses|essas)\b|"
            r"isso\b|nesse\s+caso\b|nessa\s+hipotese\b|"
            r"neste\s+caso\b|nesta\s+hipotese\b|"
            r"ele\b|ela\b|eles\b|elas\b|"
            r"qual\s+(?:o|a)\s+prazo\s+(?:disso|nesse\s+caso)\b)",
            normalizada,
        )
    )


def termos_foco_consulta(pergunta: str) -> str:
    """Consulta lexical complementar, sem presumir qual ato o usuário quis."""
    ignorados = {
        "precisa",
        "preciso",
        "precisam",
        "necessario",
        "necessaria",
        "necessarios",
        "necessarias",
        "abertura",
        "protocolo",
        "ato",
        "atos",
        "escritura",
        "escrituras",
        "publica",
        "publico",
        "checklist",
        "lavrar",
        "lavratura",
        "apresentar",
        "apresentacao",
        "levar",
        "realizar",
        "formalizar",
        "fazer",
        "quais",
        "qual",
        "quanto",
        "sobre",
        "para",
        "como",
        "onde",
        "quando",
        "isso",
        "esse",
        "essa",
        "deste",
        "dessa",
        "uma",
        "umas",
        "uns",
        "que",
        "sao",
        "documentos",
        "documento",
        "requisitos",
        "requisito",
    }
    termos = [
        termo
        for termo in re.findall(r"\b\w+\b", normalizar(pergunta))
        if len(termo) >= 4 and termo not in ignorados
    ]
    return " ".join(dict.fromkeys(termos))[:160]
