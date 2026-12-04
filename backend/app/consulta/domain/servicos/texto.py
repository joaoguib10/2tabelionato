"""Normalização de texto, idioma da resposta e segmentação em afirmações.

Migrado de app/routers/consultation.py sem alteração de regra."""

import re
import unicodedata

PADRAO_FONTE = re.compile(r"\[(FONTE-[^\]]+)\]")


PALAVRAS_INGLES = {
    "about",
    "and",
    "are",
    "because",
    "be",
    "been",
    "by",
    "can",
    "cannot",
    "content",
    "document",
    "each",
    "first",
    "for",
    "from",
    "go",
    "if",
    "in",
    "is",
    "it",
    "let",
    "need",
    "not",
    "of",
    "on",
    "only",
    "or",
    "provided",
    "second",
    "should",
    "source",
    "starting",
    "talks",
    "that",
    "the",
    "their",
    "they",
    "third",
    "this",
    "through",
    "to",
    "understand",
    "user",
    "want",
    "with",
    "would",
}


PALAVRAS_PORTUGUES = {
    "apenas",
    "artigo",
    "ata",
    "base",
    "como",
    "com",
    "conforme",
    "e",
    "da",
    "das",
    "de",
    "deve",
    "devem",
    "do",
    "dos",
    "documento",
    "documentos",
    "em",
    "essa",
    "esse",
    "esta",
    "exige",
    "ha",
    "na",
    "nao",
    "no",
    "normas",
    "o",
    "os",
    "ou",
    "para",
    "pode",
    "podem",
    "por",
    "precisa",
    "que",
    "sao",
    "se",
    "sem",
    "sim",
    "um",
    "uma",
}


PADRAO_RACIOCINIO_EXPOSTO = re.compile(
    r"(?i)\b(?:okay\s*,?\s+let'?s\s+(?:tackle|analyze|go through)|"
    r"the user (?:provided|asked|wants)|first,? i need to|"
    r"let me go through|starting with the (?:first|second|third) source|"
    r"(?:first|second|third) source \(id|"
    r"vou analisar as fontes|primeiro,? preciso entender)\b"
)


def normalizar(texto: str) -> str:
    decompleto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(
        caractere for caractere in decompleto if unicodedata.category(caractere) != "Mn"
    )


def termos_relevantes(texto: str) -> set[str]:
    ignorados = {
        "para",
        "como",
        "uma",
        "das",
        "dos",
        "que",
        "com",
        "sem",
        "por",
        "esta",
        "este",
        "isso",
        "ser",
        "sao",
        "foi",
        "deve",
        "pode",
    }
    return {
        termo
        for termo in re.findall(r"\b[\w]+\b", normalizar(texto))
        if len(termo) >= 4 and termo not in ignorados
    }


def resposta_direta_em_portugues(texto: str) -> bool:
    """Bloqueia raciocínio exposto e respostas majoritariamente em inglês."""
    texto_sem_fontes = PADRAO_FONTE.sub(" ", texto)
    if PADRAO_RACIOCINIO_EXPOSTO.search(texto_sem_fontes):
        return False

    tokens = re.findall(r"\b[a-z]+\b", normalizar(texto_sem_fontes))
    if len(tokens) < 3:
        return True

    ingles = sum(token in PALAVRAS_INGLES for token in tokens)
    portugues = sum(token in PALAVRAS_PORTUGUES for token in tokens)
    return not (ingles >= 2 and ingles > portugues and ingles / len(tokens) >= 0.12)


def possui_negacao(texto: str) -> bool:
    marcadores = {
        "nao",
        "nunca",
        "jamais",
        "sem",
        "dispensa",
        "dispensada",
        "dispensado",
        "desnecessaria",
        "desnecessario",
        "inexigivel",
        "proibida",
        "proibido",
        "vedada",
        "vedado",
    }
    palavras = set(re.findall(r"\b[\w]+\b", normalizar(texto)))
    return bool(palavras & marcadores)


def termos_com_equivalencias(texto: str) -> set[str]:
    equivalencias = {
        "ascendentes": "ascendente",
        "descendentes": "descendente",
        "demais": "outro",
        "outros": "outro",
        "outras": "outro",
        "alienante": "vendedor",
        "alienantes": "vendedor",
        "vendedora": "vendedor",
        "vendedores": "vendedor",
        "consentimento": "consentir",
        "consentido": "consentir",
        "consentida": "consentir",
        "consentidos": "consentir",
        "consentidas": "consentir",
        "consentem": "consentir",
        "expressa": "expresso",
        "expressamente": "expresso",
        "expressos": "expresso",
        "expressas": "expresso",
    }
    return {equivalencias.get(termo, termo) for termo in termos_relevantes(texto)}


def unidades_afirmativas(texto: str) -> list[str]:
    """Separa afirmações para não considerar um parágrafo inteiro fundamentado
    por uma única citação ao final de apenas uma das frases.
    """
    unidades: list[str] = []
    for linha in texto.splitlines():
        limpa = linha.strip()
        if not limpa or re.match(r"^#{1,6}\s+", limpa):
            continue
        limpa = re.sub(r"^[-*•]\s+", "", limpa)
        for unidade in separar_unidades(limpa):
            conteudo = PADRAO_FONTE.sub("", unidade).strip(" -*•")
            if len(conteudo) >= 10 and termos_relevantes(conteudo):
                unidades.append(unidade)
    return unidades


def pontuacao_e_abreviacao(texto: str, indice: int) -> bool:
    """Evita tratar abreviações e números de artigo como fim de afirmação."""
    caractere = texto[indice]
    if caractere == ".":
        anterior = texto[indice - 1] if indice > 0 else ""
        seguinte = texto[indice + 1] if indice + 1 < len(texto) else ""
        if anterior.isdigit() and seguinte.isdigit():
            return True

        prefixo = texto[: indice + 1].rstrip()
        if re.search(r"\b(?:art|artigo|n|no|inc|p|fls|etc)\.$", prefixo, re.I):
            return True
        if re.search(r"\bart\.\s*\d+(?:\.\d+)*\.$", prefixo, re.I):
            return True
    return False


def separar_unidades(texto: str) -> list[str]:
    """Divide por afirmações, sem fragmentar referências como ``Art. 1.277``."""
    unidades: list[str] = []
    inicio = 0
    for indice, caractere in enumerate(texto):
        if caractere not in ".!?;" or pontuacao_e_abreviacao(texto, indice):
            continue
        if indice + 1 < len(texto) and not texto[indice + 1].isspace():
            continue
        restante = texto[indice + 1 :].lstrip()
        if restante.startswith("[FONTE-"):
            marcador = re.match(r"\s*\[FONTE-[^\]]+\]", texto[indice + 1 :])
            if marcador:
                fim_unidade = indice + 1 + marcador.end()
                unidades.append(texto[inicio:fim_unidade])
                inicio = fim_unidade
                continue
        unidades.append(texto[inicio : indice + 1])
        inicio = indice + 1
    if inicio < len(texto):
        unidades.append(texto[inicio:])
    return unidades


def inicio_ultima_afirmacao(texto: str) -> int:
    inicio = 0
    for indice, caractere in enumerate(texto):
        if caractere == "\n" or (
            caractere in ".!?;"
            and not pontuacao_e_abreviacao(texto, indice)
            and (indice + 1 == len(texto) or texto[indice + 1].isspace())
        ):
            inicio = indice + 1
    while inicio < len(texto) and texto[inicio].isspace():
        inicio += 1
    return inicio


def chave_unidade(texto: str) -> str:
    texto_sem_fonte = PADRAO_FONTE.sub("", texto)
    texto_limpo = re.sub(r"^[-*•]\s+", "", texto_sem_fonte.strip())
    texto_limpo = texto_limpo.strip(" -*•.,;:")
    return re.sub(r"\s+", " ", texto_limpo).casefold()
