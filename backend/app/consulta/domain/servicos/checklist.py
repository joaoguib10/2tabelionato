"""Detecção e conferência de respostas em formato de checklist documental.

Migrado de app/routers/consultation.py sem alteração de regra."""

import re

from app.consulta.domain.servicos.citacoes import PADRAO_FUNDAMENTACAO
from app.consulta.domain.servicos.temas import (
    pergunta_pede_requisitos_gerais,
    termos_foco_consulta,
)
from app.consulta.domain.servicos.texto import (
    normalizar,
    termos_relevantes,
    unidades_afirmativas,
)
from app.consulta.domain.valores import Fonte

PADRAO_ITEM_CHECKLIST = re.compile(
    r"^\s*(?:[-*•–—]\s+|\d{1,3}\s*[.)]\s+|[a-zA-Z]\s*[.)]\s+|"
    r"[IVXLCDM]+\s*[-–—.)]\s+)(.+)$",
    re.IGNORECASE,
)


PADRAO_CABECALHO_SECAO_CHECKLIST = re.compile(
    r"^(?:pessoas?\s+juridicas?|vendedor(?:es|a|as)?|comprador(?:es|a|as)?|"
    r"outorgante(?:s)?|outorgado(?:s)?|alienante(?:s)?|adquirente(?:s)?|"
    r"doador(?:es|a|as)?|donatario(?:s)?|do\s+imovel|informar|"
    r"documentos?\s+necessarios)\b"
)


def fonte_tem_formato_checklist(resultados: list[Fonte]) -> bool:
    padrao_titulo = re.compile(r"\b(?:checklist|lista de (?:documentos|requisitos))\b")
    padrao_item = re.compile(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S")
    padrao_cabecalho = re.compile(r"\bdocumentos? necessarios\b")
    return any(
        padrao_titulo.search(normalizar(fonte.get("documento", "")))
        or (
            padrao_cabecalho.search(normalizar(fonte.get("conteudo", "")))
            and len(padrao_item.findall(fonte.get("conteudo", ""))) >= 2
        )
        for fonte in resultados
    )


def grupo_tem_formato_checklist(fontes: list[Fonte]) -> bool:
    if fonte_tem_formato_checklist(fontes):
        return True
    texto = mesclar_chunks_checklist(fontes)
    return bool(
        re.search(r"\bdocumentos? necessarios\b", normalizar(texto))
        and len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S", texto)) >= 2
    )


def resposta_checklist_satisfatoria(
    pergunta: str,
    resposta: str,
    resultados: list[Fonte],
) -> bool:
    if not pergunta_pede_requisitos_gerais(pergunta) or not fonte_tem_formato_checklist(
        resultados
    ):
        return True

    corpo = PADRAO_FUNDAMENTACAO.split(resposta, maxsplit=1)[0].strip()
    termos_foco = {
        termo[:5] for termo in termos_relevantes(termos_foco_consulta(pergunta))
    }
    termos_resposta = {termo[:5] for termo in termos_relevantes(corpo)}
    menciona_o_assunto = not termos_foco or bool(termos_foco & termos_resposta)
    tem_desenvolvimento = len(corpo) >= 120 or len(unidades_afirmativas(corpo)) >= 2
    etiquetas = etiquetas_itens_checklist(resultados)
    itens_abordados = sum(bool(etiqueta & termos_resposta) for etiqueta in etiquetas)
    cobertura_minima = min(2, len(etiquetas))
    return (
        menciona_o_assunto
        and tem_desenvolvimento
        and itens_abordados >= cobertura_minima
    )


def limpar_linha_checklist(linha: str) -> str:
    linha = linha.strip()
    if not linha or re.fullmatch(r"[_=\-–—\s]{3,}", linha):
        return ""

    if "@" in linha:
        cabecalho = re.search(
            r"(?i)\b(?:pessoa(?:s)?\s+j[uú]r[ií]dica(?:s)?|do\s+im[oó]vel|informar|"
            r"documentos?\s+necess[aá]rios)\b.*$",
            linha,
        )
        if cabecalho:
            linha = cabecalho.group(0)
        else:
            email = re.search(
                r"[\w.+-]+@[\w.-]+?\.(?:com\.br|org\.br|net\.br|gov\.br|"
                r"edu\.br|com|org|net|gov|edu|br)",
                linha,
                flags=re.IGNORECASE,
            )
            # Rodapés de contato às vezes ficam concatenados com a continuação
            # de um item durante a extração. Retém essa continuação após o e-mail.
            linha = linha[email.end() :].lstrip(" .,;:-–—") if email else ""

    linha = re.sub(
        r"(?i)\s*[\[(]?\s*(?:dispon[ií]vel em|pode ser obtida em|"
        r"solicite a via(?:\s+digital)?).*?$",
        "",
        linha,
    )
    if re.match(r"(?i)^(?:digital\s+e\s+encaminhe|nos\s+encaminhe)\b", linha):
        return ""

    linha = re.sub(
        r"\s*\([^)]*(?:https?://|www\.|dispon[ií]vel em|pode ser obtida em)[^)]*\)",
        "",
        linha,
        flags=re.IGNORECASE,
    )
    linha = re.sub(r"https?://\S+|www\.\S+", "", linha, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", linha).strip()


def linha_inicia_cabecalho_checklist(linha: str, item_ativo: bool) -> bool:
    normalizada = normalizar(linha)
    if linha.endswith(":"):
        if not item_ativo:
            return True
        return bool(PADRAO_CABECALHO_SECAO_CHECKLIST.match(normalizada))
    if item_ativo:
        return bool(PADRAO_CABECALHO_SECAO_CHECKLIST.match(normalizada))
    if len(linha) > 100 or re.search(r"[.!?;]$", linha):
        return False
    return bool(
        re.match(
            r"^(?:do\b|da\b|dos\b|das\b|para\s+pessoas?\b|pessoas?\s+juridicas?\b|"
            r"imovel\b|informar\b|documentos?\s+necessarios\b)",
            normalizada,
        )
    )


def extrair_secoes_checklist(  # noqa: C901 (copiada sem alteração; decompor em etapa própria)
    texto: str,
) -> list[tuple[str, list[str]]]:
    secoes: list[tuple[str, list[str]]] = []
    secao_atual = "Itens do checklist"
    item_atual = ""
    cabecalho_pendente = ""

    def obter_secao(titulo: str) -> list[str]:
        for titulo_existente, itens in secoes:
            if titulo_existente == titulo:
                return itens
        secoes.append((titulo, []))
        return secoes[-1][1]

    def salvar_item() -> None:
        nonlocal item_atual
        item = re.sub(r"\s+", " ", item_atual).strip(" ;,.–—-")
        item_atual = ""
        if len(item) >= 8:
            itens = obter_secao(secao_atual)
            chave = normalizar(item)
            if all(normalizar(existente) != chave for existente in itens):
                itens.append(item)

    def salvar_cabecalho() -> None:
        nonlocal secao_atual, cabecalho_pendente
        titulo = re.sub(r"\s+", " ", cabecalho_pendente).strip(" :;,.\t")
        cabecalho_pendente = ""
        if titulo:
            secao_atual = titulo
            obter_secao(secao_atual)

    for original in texto.splitlines():
        if re.fullmatch(r"[_=\-–—\s]{3,}", original.strip()):
            salvar_cabecalho()
            salvar_item()
            continue
        linha = limpar_linha_checklist(original)
        if not linha:
            continue

        item = PADRAO_ITEM_CHECKLIST.match(linha)
        if item:
            salvar_cabecalho()
            salvar_item()
            item_atual = item.group(1).strip()
            continue

        if linha_inicia_cabecalho_checklist(linha, bool(item_atual)):
            salvar_item()
            cabecalho_pendente = " ".join(
                parte for parte in (cabecalho_pendente, linha) if parte
            )
            if linha.endswith(":") or len(linha) <= 80:
                salvar_cabecalho()
            continue

        if cabecalho_pendente:
            cabecalho_pendente = f"{cabecalho_pendente} {linha}".strip()
            if linha.endswith(":") or len(cabecalho_pendente) >= 180:
                salvar_cabecalho()
            continue

        if item_atual:
            item_atual = f"{item_atual} {linha}".strip()
        elif not secoes:
            cabecalho_pendente = linha

    salvar_item()
    salvar_cabecalho()
    return [(titulo, itens) for titulo, itens in secoes if itens]


def mesclar_chunks_checklist(fontes: list[Fonte]) -> str:
    por_pagina: dict[int, list[Fonte]] = {}
    for fonte in fontes:
        por_pagina.setdefault(int(fonte.get("pagina") or 0), []).append(fonte)

    paginas = []
    for pagina in sorted(por_pagina):
        texto_pagina = ""
        for fonte in sorted(
            por_pagina[pagina], key=lambda item: int(item.get("posicao") or 0)
        ):
            trecho = fonte.get("conteudo") or ""
            sobreposicao = 0
            maximo = min(500, len(texto_pagina), len(trecho))
            for tamanho in range(maximo, 0, -1):
                if texto_pagina[-tamanho:] == trecho[:tamanho]:
                    sobreposicao = tamanho
                    break
            texto_pagina += trecho[sobreposicao:] if sobreposicao else f"\n{trecho}"
        paginas.append(texto_pagina)
    return "\n\n".join(paginas)


def etiquetas_itens_checklist(resultados: list[Fonte]) -> list[set[str]]:
    termos_genericos = {
        "apresentar",
        "apresentacao",
        "documento",
        "documentos",
        "certidao",
        "certidoes",
        "necessario",
        "necessaria",
        "exigido",
        "exigida",
        "informar",
        "informacao",
        "requisito",
        "requisitos",
        "fornecer",
        "comprovar",
    }
    grupos: dict[str, list[Fonte]] = {}
    for fonte in resultados:
        documento_id = fonte.get("documento_id")
        if documento_id:
            grupos.setdefault(str(documento_id), []).append(fonte)

    for fontes in grupos.values():
        if not grupo_tem_formato_checklist(fontes):
            continue
        secoes = extrair_secoes_checklist(mesclar_chunks_checklist(fontes))
        etiquetas = []
        for _, itens in secoes:
            for item in itens:
                etiqueta = item.split(":", maxsplit=1)[0]
                termos = {
                    termo[:5]
                    for termo in termos_relevantes(etiqueta)
                    if termo not in termos_genericos
                }
                if termos:
                    etiquetas.append(termos)
        if etiquetas:
            return etiquetas
    return []
