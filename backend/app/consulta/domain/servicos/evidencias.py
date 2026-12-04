"""Comprovação local de que o trecho citado pelo provedor está na fonte aprovada."""

import hashlib
import re
import unicodedata


def hash_fonte(texto: str, metadado: str) -> str:
    return hashlib.sha256(f"{metadado}\n{texto}".encode()).hexdigest()


def texto_normalizado(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.casefold())
    sem_marca = "".join(
        caractere for caractere in base if unicodedata.category(caractere) != "Mn"
    )
    return " ".join(re.findall(r"[\w]+", sem_marca))


def trecho_comprovado(texto_local: str, trecho_remoto: str) -> bool:
    local = texto_normalizado(texto_local)
    remoto = texto_normalizado(trecho_remoto)
    return len(remoto) >= 35 and remoto in local


PALAVRAS_FONTE_GENERICAS = {
    "aquele",
    "aqueles",
    "aquela",
    "aquelas",
    "art",
    "artigo",
    "como",
    "com",
    "deve",
    "devem",
    "esse",
    "essa",
    "estes",
    "estas",
    "pela",
    "pelas",
    "pelo",
    "pelos",
    "para",
    "que",
    "sobre",
    "uma",
    "umas",
    "uns",
}


def termos_chave_fonte(texto: str) -> set[str]:
    equivalencias: dict[str, str] = {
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
    termos: list[str] = re.findall(r"\b[\w]+\b", texto_normalizado(texto))
    return {
        equivalencias.get(termo, termo)
        for termo in termos
        if len(termo) >= 4 and termo not in PALAVRAS_FONTE_GENERICAS
    }
