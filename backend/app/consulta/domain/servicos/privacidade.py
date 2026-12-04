"""Guarda de privacidade: só perguntas gerais, sem dado identificador, podem sair da VM."""

import re

REGEX_DADO_PESSOAL = re.compile(
    r"(?i)(?:\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|"
    r"\b\d{2}\.\d{3}\.\d{4}/\d{4}-\d{2}\b|"
    r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b|"
    r"\b\d{11,14}\b|"
    r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b|"
    r"\b(?:\+?55\s*)?(?:\(?\d{2}\)?\s*)?9?\d{4}[-. ]?\d{4}\b|"
    r"\b\d{5}-?\d{3}\b|"
    r"\b(?:matr[ií]cula|protocolo|processo|conta)\s*(?:n[º°.]?\s*)?[:#-]?\s*"
    # A palavra seguinte precisa parecer um identificador real: pelo menos
    # quatro caracteres e ao menos um dígito. Sem isso, frases como
    # "a matrícula precisa ser atualizada" eram bloqueadas por engano.
    r"(?=[\w./-]{4,}\b)(?=[\w./-]*\d)[\w./-]{4,}\b)"
)


REGEX_PEDIDO_PRIVADO = re.compile(
    r"(?i)\b(?:meu|minha|meus|minhas|cliente|caso concreto|este processo|"
    r"neste processo|documento anexado|arquivo anexado|parte envolvida|"
    r"comprei|vendi|herdei|recebi|minha situação|meu caso|nesta matrícula|"
    r"conforme a certidão)\b"
)


REGEX_NOME_PROVAVEL = re.compile(
    r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{2,}"
    r"(?:\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{2,}){1,2}\b"
)


FRASES_LEGAIS_GENERICAS = (
    "ata notarial",
    "código civil",
    "código de normas",
    "código de processo civil",
    "código tributário nacional",
    "constituição federal",
    "conselho nacional de justiça",
    "lei geral de proteção de dados",
    "lei federal",
    "resolução cnj",
    "escritura pública",
    "união estável",
    "compra e venda",
    "inventário extrajudicial",
)


REGEX_ROTULO_IDENTIFICADOR = re.compile(
    r"(?i)\b(?:nome completo|outorgante|outorgado|vendedor|comprador|"
    r"doador|donat[aá]rio|residente e domiciliado|endereço)\s*[:,-]"
)


def consulta_publica_segura(pergunta: str) -> bool:
    """Permite somente perguntas gerais sem dados identificadores aparentes."""
    texto = pergunta.strip()
    if not texto or len(texto) > 1_800:
        return False
    sem_referencias_legais = texto
    for frase in FRASES_LEGAIS_GENERICAS:
        sem_referencias_legais = re.sub(
            re.escape(frase),
            " ",
            sem_referencias_legais,
            flags=re.IGNORECASE,
        )
    return not (
        REGEX_DADO_PESSOAL.search(texto)
        or REGEX_PEDIDO_PRIVADO.search(texto)
        or REGEX_ROTULO_IDENTIFICADOR.search(texto)
        or REGEX_NOME_PROVAVEL.search(sem_referencias_legais)
    )
