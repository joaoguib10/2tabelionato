"""Tokens, temas e referências a artigos usados na busca local (copiado de consultation_knowledge_service)."""

import re
import unicodedata
from difflib import SequenceMatcher

MAX_REVISOES_RESPONDIDAS = 1_000


MAX_FONTES_HUMANAS = 6


PALAVRAS_IGNORADAS = {
    "a",
    "as",
    "ao",
    "aos",
    "com",
    "como",
    "da",
    "das",
    "de",
    "do",
    "dos",
    "e",
    "em",
    "essa",
    "esse",
    "esta",
    "este",
    "foi",
    "for",
    "na",
    "nas",
    "no",
    "nos",
    "o",
    "os",
    "ou",
    "para",
    "pela",
    "pelas",
    "pelo",
    "pelos",
    "por",
    "qual",
    "quais",
    "que",
    "se",
    "sem",
    "sao",
    "ser",
    "um",
    "uma",
    "umas",
    "uns",
    "precisa",
    "precisam",
    "preciso",
    "necessario",
    "necessaria",
    "necessarios",
    "necessarias",
    "abertura",
    "protocolo",
    "ato",
    "atos",
    "publica",
    "publico",
    "escritura",
    "escrituras",
    "lavrar",
    "lavratura",
    "apresentar",
    "apresentacao",
    "levar",
    "realizar",
    "formalizar",
    "fazer",
    "sobre",
    "deve",
    "devem",
    "pode",
    "podem",
    "tem",
    "ter",
    "vou",
    "iniciar",
    "inicia",
    "inicio",
    "iniciando",
    "quero",
    "quer",
    "querer",
    "gostaria",
    "desejo",
    "deseja",
    "desejam",
    "poderia",
    "poderiam",
    "senhor",
    "senhora",
    "tipo",
    "especifico",
    "especifica",
    "pergunta",
    "resposta",
    "contexto",
    "confirmado",
    "usuario",
    "mensagem",
    "atual",
}


ALIAS_TEMAS = {
    "COMPRA_VENDA": {
        "compra",
        "venda",
        "comprador",
        "compradora",
        "vendedor",
        "vendedora",
        "alienante",
        "adquirente",
        "imovel",
    },
    "INVENTARIO": {
        "inventario",
        "inventariante",
        "partilha",
        "herdeiro",
        "heranca",
        "espolio",
    },
    "DOACAO": {"doacao", "doador", "donatario", "liberalidade"},
    "ATA_NOTARIAL": {"ata", "notarial", "notario"},
    "CESSAO": {"cessao", "cedente", "cessionario"},
    "DISSOLUCAO_UNIAO_ESTAVEL": {"dissolucao", "uniao", "estavel"},
}


REGEX_IDENTIFICADOR_PESSOAL = re.compile(
    r"(?i)(?:\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|"
    r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b|"
    r"\b\d{11,14}\b|\b[^\s@]+@[^\s@]+\.[^\s@]+\b|"
    r"\b(?:\+?55\s*)?(?:\(?\d{2}\)?\s*)?9?\d{4}[-. ]?\d{4}\b)"
)


TERMOS_INTENCAO_BUSCA = {
    "documento",
    "checklist",
    "requisito",
    "necessidade",
    "exigencia",
    "apresentar",
    "apresentacao",
    "levar",
    "precisa",
    "preciso",
    "necessario",
}


def normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFD", texto.casefold())
    return "".join(
        caractere
        for caractere in sem_acentos
        if unicodedata.category(caractere) != "Mn"
    )


def _tokens(texto: str) -> set[str]:
    tokens = set()
    for token in re.findall(r"\b[\w]+\b", normalizar(texto)):
        if len(token) < 3 or token in PALAVRAS_IGNORADAS:
            continue
        if token.endswith("oes"):
            token = f"{token[:-3]}ao"
        elif token.endswith("s"):
            token = token[:-1]
        tokens.add(token)
    return tokens


def _tema(texto: str) -> str | None:
    tokens = _tokens(texto)
    temas = [
        nome
        for nome, aliases in ALIAS_TEMAS.items()
        if tokens & {alias.rstrip("s") for alias in aliases}
    ]
    return temas[0] if len(temas) == 1 else None


def pontuar_consulta(texto_consulta: str, texto_alvo: str) -> float:
    termos_consulta = _tokens(texto_consulta)
    if not termos_consulta:
        return 0.0
    termos_alvo = _tokens(texto_alvo)
    tema = _tema(texto_consulta)
    aliases_tema = {alias.rstrip("s") for alias in ALIAS_TEMAS[tema]} if tema else set()
    termos_especificos = {
        termo
        for termo in termos_consulta - aliases_tema
        if not termo_parece_erro_de_termo_generico(termo)
    }
    termos_correspondentes = termos_consulta & termos_alvo
    tema_correspondente = bool(termos_correspondentes & aliases_tema)

    if tema and not tema_correspondente:
        return 0.0
    if termos_especificos and not (termos_especificos & termos_alvo):
        return 0.0

    minimo = 1 if len(termos_consulta) <= 2 else 2
    if not tema and len(termos_correspondentes) < minimo:
        return 0.0

    proporcao = len(termos_correspondentes) / len(termos_consulta)
    return round(min(0.99, 0.55 + proporcao * 0.4), 4)


def termo_parece_erro_de_termo_generico(termo: str) -> bool:
    """Ignora erro ortográfico próximo de palavra funcional conhecida.

    Isso permite recuperar um entendimento pelo ato corretamente identificado
    sem deixar que um typo em palavras como ``escritura`` descarte a fonte.
    Termos jurídicos específicos continuam exigindo correspondência exata.
    """
    if len(termo) < 6:
        return False
    return any(
        len(palavra) >= 6
        and abs(len(termo) - len(palavra)) <= 2
        and SequenceMatcher(None, termo, palavra).ratio() >= 0.84
        for palavra in PALAVRAS_IGNORADAS
    )


def padrao_termo_sql(termo: str) -> str:
    escapado = termo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escapado}%"


def termos_sqlite(consulta: str) -> list[str]:
    """Mantém acentos no fallback SQLite, cujo LIKE não aplica unaccent."""
    termos = set()
    for termo_original in re.findall(r"\b[\w]+\b", consulta.casefold()):
        termo_normalizado = normalizar(termo_original)
        if len(termo_normalizado) >= 3 and termo_normalizado not in PALAVRAS_IGNORADAS:
            termos.add(termo_original)
    return sorted(termos)


def _referencias_artigo(texto: str) -> list[str]:
    """Extrai referências explícitas a artigos, normalizando separadores numéricos.

    Assim, a pergunta "artigo 1647" corresponde ao metadado "Art. 1.647" sem
    cadastrar artigos específicos nem depender da busca textual do PostgreSQL.
    """
    normalizado = normalizar(texto)
    referencias = []
    for match in re.finditer(
        r"\bart(?:igo)?\.?\s*((?:\d+\.)*\d+(?:-[a-z])?)\b",
        normalizado,
    ):
        referencias.append(re.sub(r"[^0-9a-z]", "", match.group(1)))
    return list(dict.fromkeys(referencias))


def variantes_numero_artigo(referencia: str) -> set[str]:
    digitos = "".join(caractere for caractere in referencia if caractere.isdigit())
    sufixo = "".join(caractere for caractere in referencia if caractere.isalpha())
    if not digitos:
        return set()
    variantes = {digitos}
    if len(digitos) > 3:
        variantes.add(f"{digitos[:-3]}.{digitos[-3:]}")
    return {f"{variante}{('-' + sufixo) if sufixo else ''}" for variante in variantes}
