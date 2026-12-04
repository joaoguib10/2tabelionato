"""Validação das citações: só exibe afirmações com apoio textual na fonte.

Migrado de app/routers/consultation.py sem alteração de regra."""

import math
import re

from app.consulta.domain.servicos.temas import pergunta_pede_requisitos_gerais
from app.consulta.domain.servicos.texto import (
    PADRAO_FONTE,
    chave_unidade,
    inicio_ultima_afirmacao,
    normalizar,
    possui_negacao,
    separar_unidades,
    termos_com_equivalencias,
    termos_relevantes,
    unidades_afirmativas,
)
from app.consulta.domain.valores import Fonte

PADRAO_FUNDAMENTACAO = re.compile(
    r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?fundamentação(?:\*\*)?\s*:?[^\n]*$"
)


RESPOSTA_BASE_INSUFICIENTE = (
    "A base foi consultada, mas os trechos recuperados não sustentaram evidência "
    "direta suficiente para validar a resposta gerada. Isso não significa que o "
    "documento esteja ausente: a resposta foi limitada para não atribuir à fonte "
    "algo que ela não confirma. Delimite o ponto ou encaminhe a pergunta para revisão."
)


def negacao_contraditoria(afirmacao: str, conteudo_fonte: str) -> bool:
    """Compara a polaridade com a parte da fonte lexicalmente relacionada.

    Um chunk pode reunir várias regras positivas e negativas. Comparar a
    afirmação com o chunk inteiro cria falsos negativos quando uma negação
    aparece em outro artigo, parágrafo ou inciso.
    """
    termos = termos_com_equivalencias(afirmacao)
    if not termos:
        return False

    unidades = [
        unidade
        for unidade in separar_unidades(conteudo_fonte)
        if termos_relevantes(unidade)
    ]
    pontuacoes = [
        len(termos & termos_com_equivalencias(unidade)) for unidade in unidades
    ]
    melhor_pontuacao = max(pontuacoes, default=0)
    minimo = max(2, math.ceil(len(termos) * 0.35))
    if melhor_pontuacao < minimo:
        return False

    unidades_correspondentes = [
        unidade
        for unidade, pontuacao in zip(unidades, pontuacoes, strict=True)
        if pontuacao == melhor_pontuacao
    ]
    polaridade_afirmacao = possui_negacao(afirmacao)
    return any(
        possui_negacao(unidade) != polaridade_afirmacao
        for unidade in unidades_correspondentes
    )


def afirmacao_respeita_escopo(afirmacao: str, conteudo_fonte: str) -> bool:
    afirmacao_normalizada = normalizar(afirmacao)
    fonte_normalizada = normalizar(conteudo_fonte)
    escopos = (
        ("adjudicacao compulsoria", ("adjudicacao compulsoria",)),
        (
            "direitos hereditarios",
            ("hereditario", "heranca", "coerdeiro", "quinhao"),
        ),
        ("coerdeiro", ("hereditario", "heranca", "coerdeiro")),
        ("alienado fiduciariamente", ("fiduciario", "alienacao fiduciaria")),
        ("cedulas de credito imobiliarias", ("cedula de credito",)),
        ("renuncia do usufruto", ("usufruto",)),
    )
    return all(
        marcador not in fonte_normalizada
        or any(termo in afirmacao_normalizada for termo in termos_de_escopo)
        for marcador, termos_de_escopo in escopos
    )


def referencia_visivel(resultado: Fonte) -> str:
    referencia = resultado["documento"]
    if resultado.get("artigo"):
        return f"{referencia}, {resultado['artigo']}"
    if resultado.get("pagina") is not None:
        return f"{referencia}, página {resultado['pagina']}"
    if resultado.get("localizacao"):
        return f"{referencia}, {resultado['localizacao']}"
    return f"{referencia}, trecho identificado"


def citacao_tem_apoio(afirmacao: str, fonte: Fonte) -> bool:
    numeros_afirmacao = set(re.findall(r"\b\d+(?:[./-]\d+)*\b", afirmacao))
    numeros_fonte = set(re.findall(r"\b\d+(?:[./-]\d+)*\b", fonte["conteudo"]))
    if not numeros_afirmacao.issubset(numeros_fonte):
        return False
    if negacao_contraditoria(afirmacao, fonte["conteudo"]):
        return False
    if not afirmacao_respeita_escopo(afirmacao, fonte["conteudo"]):
        return False

    termos_afirmacao = termos_com_equivalencias(afirmacao)
    termos_fonte = termos_com_equivalencias(fonte["conteudo"])
    if not termos_afirmacao:
        return False

    # Em listas de alternativas, a sobreposição geral pode esconder um item
    # acrescentado sem respaldo. Verifica cada item quando há um marcador claro
    # de enumeração; em caso de dúvida, a resposta falha de forma conservadora.
    afirmacao_normalizada = normalizar(afirmacao)
    marcador_lista = re.search(
        r"\b(?:admit\w*|inclu\w*|aceit\w*|compreend\w*|consist\w*)\b:?\s*",
        afirmacao_normalizada,
    )
    if marcador_lista:
        inicio_lista = marcador_lista.end()
        dois_pontos = afirmacao_normalizada.rfind(":")
        if dois_pontos >= inicio_lista:
            inicio_lista = dois_pontos + 1
        trecho_lista = afirmacao_normalizada[inicio_lista:]
        itens = [
            item.strip(" :;.!?()")
            for item in re.split(r"\s*,\s*|\s+e\s+", trecho_lista)
        ]
        itens = [item for item in itens if termos_relevantes(item)]
        if len(itens) >= 2 and any(
            not termos_relevantes(item).issubset(termos_fonte) for item in itens
        ):
            return False

    termos_comuns = termos_afirmacao & termos_fonte
    minimo = (
        len(termos_afirmacao)
        if len(termos_afirmacao) <= 2
        else max(
            2,
            math.ceil(len(termos_afirmacao) * 0.35),
        )
    )
    return len(termos_comuns) >= minimo


def limpar_afirmacao_validada(texto: str) -> str:
    texto = PADRAO_FONTE.sub("", texto).strip()
    texto = re.sub(r"^[-*•]\s+", "", texto)
    texto = re.sub(r"^(?:[IVXLCDM]+|[A-Z])\s*(?:[.)]|[-–—])\s+", "", texto)
    texto = re.sub(
        r"^(?:Além disso|Também|Ademais|Por outro lado),?\s+", "", texto, flags=re.I
    )
    return texto.rstrip(" .;:")


def combinar_afirmacoes_validas(afirmacoes: list[str]) -> str | None:
    if len(afirmacoes) < 2:
        return None
    tokens = [list(re.finditer(r"\S+", item)) for item in afirmacoes]
    limite = min(map(len, tokens))
    comuns = 0
    while comuns < limite:
        valores = {normalizar(item[comuns].group().strip(" ,;:.")) for item in tokens}
        if len(valores) != 1 or not next(iter(valores)):
            break
        comuns += 1
    if comuns < 3:
        return None

    prefixo = afirmacoes[0][: tokens[0][comuns - 1].end()].rstrip(" ,;:")
    complementos = [
        afirmacao[token[comuns - 1].end() :].strip(" ,;:")
        for afirmacao, token in zip(afirmacoes, tokens, strict=True)
    ]
    if any(not complemento for complemento in complementos):
        return None
    return f"{prefixo} {'; '.join(complementos)}"


def formatar_afirmacoes_parciais(  # noqa: C901 (copiada sem alteração; decompor em etapa própria)
    afirmacoes_validadas: list[tuple[str, str]],
    resultados_por_id: dict[str, Fonte],
    pergunta: str | None = None,
) -> str:
    agrupadas: dict[str, list[str]] = {}
    for afirmacao, fonte_id in afirmacoes_validadas:
        limpa = limpar_afirmacao_validada(afirmacao)
        if not limpa:
            continue
        grupo = agrupadas.setdefault(fonte_id, [])
        termos_novos = {termo[:5] for termo in termos_relevantes(limpa)}
        redundante = any(
            chave_unidade(limpa) == chave_unidade(item)
            or (
                len(termos_novos) >= 3
                and len(
                    termos_atuais := {termo[:5] for termo in termos_relevantes(item)}
                )
                >= 3
                and len(termos_novos & termos_atuais)
                / min(len(termos_novos), len(termos_atuais))
                >= 0.7
            )
            for item in grupo
        )
        if not redundante:
            grupo.append(limpa)

    paragrafos = []
    for fonte_id, afirmacoes in agrupadas.items():
        if afirmacoes and ":" in afirmacoes[0]:
            fim_lista = 1
            while (
                fim_lista < len(afirmacoes)
                and afirmacoes[fim_lista]
                and afirmacoes[fim_lista][0].islower()
            ):
                fim_lista += 1
            if fim_lista > 1:
                itens = [item.rstrip(" .;:") for item in afirmacoes[:fim_lista]]
                paragrafos.append("; ".join(itens))
                afirmacoes = afirmacoes[fim_lista:]
        if not afirmacoes:
            continue
        combinada = combinar_afirmacoes_validas(afirmacoes)
        if combinada and citacao_tem_apoio(combinada, resultados_por_id[fonte_id]):
            paragrafos.append(combinada)
        else:
            paragrafos.extend(afirmacoes)
    frases: list[str] = []
    for item in paragrafos:
        limpa = item.strip(" .;:")
        if not limpa:
            continue
        if frases and limpa[0].islower():
            frases[-1] = f"{frases[-1]}; {limpa}"
        else:
            frases.append(limpa)
    if pergunta is not None and pergunta_pede_requisitos_gerais(pergunta):
        corpo = "\n\n".join(f"- {item.rstrip(' .;:')}." for item in frases)
    else:
        corpo = " ".join(f"{item}." for item in frases)
    fundamentacao = formatar_fundamentacao(
        list(dict.fromkeys(fonte_id for _, fonte_id in afirmacoes_validadas)),
        resultados_por_id,
    )
    if pergunta is None or pergunta_pede_requisitos_gerais(pergunta):
        aviso_parcial = (
            "A base confirma os trechos citados, mas não confirma um checklist completo "
            "para esta pergunta; confira os demais requisitos nos documentos aplicáveis."
        )
    else:
        aviso_parcial = (
            "A base permite confirmar apenas os trechos citados; delimite o aspecto "
            "que deseja aprofundar."
        )
    complemento = "\n\n".join(item for item in (fundamentacao, aviso_parcial) if item)
    return f"{corpo}\n\n{complemento}" if complemento else corpo


def juntar_referencias(referencias: list[str]) -> str:
    if len(referencias) < 2:
        return "".join(referencias)
    if len(referencias) == 2:
        return " e ".join(referencias)
    return f"{', '.join(referencias[:-1])} e {referencias[-1]}"


def formatar_fundamentacao(
    fonte_ids: list[str],
    resultados_por_id: dict[str, Fonte],
) -> str:
    grupos: dict[str, dict[str, list[str]]] = {}
    for fonte_id in fonte_ids:
        fonte = resultados_por_id.get(fonte_id)
        if not fonte:
            continue
        documento = fonte["documento"]
        grupo = grupos.setdefault(documento, {"artigos": [], "outras": []})
        artigo = fonte.get("artigo")
        if artigo:
            numero = re.sub(r"(?i)^art(?:igo)?\.?\s*", "", artigo).strip()
            if numero and numero not in grupo["artigos"]:
                grupo["artigos"].append(numero)
        else:
            referencia = referencia_visivel(fonte)
            if referencia not in grupo["outras"]:
                grupo["outras"].append(referencia)

    referencias = []
    for documento, grupo in grupos.items():
        artigos = grupo["artigos"]
        itens = []
        if artigos:
            rotulo = "Art." if len(artigos) == 1 else "arts."
            itens.append(f"{rotulo} {juntar_referencias(artigos)}")
        itens.extend(
            referencia.removeprefix(f"{documento}, ") for referencia in grupo["outras"]
        )
        if itens:
            referencias.append(f"{documento}, {', '.join(itens)}")
    return f"Fundamentação: {juntar_referencias(referencias)}." if referencias else ""


def remover_referencias_inline(texto: str) -> str:
    texto = re.sub(
        r"\([^()]{0,100}?(?:art(?:igo)?\.?\s*\d|p[aá]gina\s*\d)[^()]*\)",
        "",
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r"(?i)(?:\b(?:conforme|nos termos (?:do|de)|previsto (?:no|na)|"
        r"prevista (?:no|na))\s+)?(?:o\s+)?art(?:igo)?\.?\s*"
        r"\d+(?:\.\d+)*(?:\s*,?\s*§\s*\d+[º°o]?)?",
        "",
        texto,
    )
    texto = re.sub(r"(?i)\b(?:página|p\.)\s*\d+\b", "", texto)
    texto = re.sub(r"(?i)\b(?:do|da)\s+código de normas\b", "", texto)
    texto = re.sub(r"\(\s*\)|\[\s*\]", "", texto)
    texto = re.sub(r"\s+([,.;:])", r"\1", texto)
    texto = re.sub(r"([,;:])\s*([.!?])", r"\2", texto)
    texto = re.sub(r"[,;]\s*(?=\n|$)", "", texto)
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    return texto.strip()


def atribuir_fontes_com_apoio_textual(
    resposta: str,
    resultados: list[Fonte],
) -> str:
    """Associa cada afirmação somente a um trecho que passe pelo verificador."""
    texto = PADRAO_FONTE.sub("", resposta)
    fontes_disponiveis = [item for item in resultados if item.get("id_contexto")]
    if not fontes_disponiveis:
        fontes_disponiveis = resultados

    insercoes: list[tuple[int, str]] = []
    cursor = 0
    for unidade in unidades_afirmativas(texto):
        inicio = texto.find(unidade, cursor)
        if inicio < 0:
            continue
        cursor = inicio + len(unidade)
        afirmacao = unidade.strip()
        termos = termos_relevantes(afirmacao)
        if not termos:
            continue

        apoiadores = [
            fonte for fonte in fontes_disponiveis if citacao_tem_apoio(afirmacao, fonte)
        ]
        if not apoiadores:
            continue

        def pontuacao_fonte(fonte: Fonte) -> tuple[float, float]:
            termos_fonte = termos_relevantes(fonte["conteudo"])
            # Usada no mesmo laço, pelo max() abaixo: não há captura tardia.
            cobertura = len(termos & termos_fonte) / len(termos)  # noqa: B023
            return cobertura, float(fonte.get("similaridade") or 0.0)

        fonte = max(apoiadores, key=pontuacao_fonte)
        identificador_contexto = fonte.get("id_contexto") or fonte["fonte_id"]
        insercoes.append((inicio + len(unidade), f" [{identificador_contexto}]"))

    for indice, marcador in reversed(insercoes):
        texto = f"{texto[:indice]}{marcador}{texto[indice:]}"
    return texto


def garantir_citacoes(  # noqa: C901 (copiada sem alteração; decompor em etapa própria)
    resposta: str,
    resultados: list[Fonte],
    pergunta: str | None = None,
) -> tuple[str, list[str], str]:
    resposta = atribuir_fontes_com_apoio_textual(resposta, resultados)
    resultados_por_id = {}
    for item in resultados:
        resultados_por_id[item["fonte_id"]] = item
        if item.get("id_contexto"):
            resultados_por_id[item["id_contexto"]] = item
    citados: list[str] = []
    unidades_citadas_por_bloco: set[str] = set()
    afirmacoes_validadas: list[tuple[str, str]] = []

    def validar(ocorrencia: re.Match) -> str:
        fonte_id = ocorrencia.group(1)
        fonte = resultados_por_id.get(fonte_id)
        if fonte is None:
            return ""
        prefixo = resposta[: ocorrencia.start()].rstrip()
        if prefixo.endswith((".", ";", ":")):
            prefixo = prefixo[:-1].rstrip()

        quebra_paragrafo = prefixo.rfind("\n\n")
        inicio_paragrafo = quebra_paragrafo + 2 if quebra_paragrafo >= 0 else 0
        paragrafo = prefixo[inicio_paragrafo:]
        paragrafo = re.sub(
            r"(?im)(?:^|\n)\s*(?:id\s+da\s+fonte|fonte)\s*$",
            "",
            paragrafo,
        ).strip()
        if PADRAO_FONTE.search(paragrafo):
            inicio = inicio_ultima_afirmacao(prefixo)
            afirmacao = PADRAO_FONTE.sub("", prefixo[inicio:])
            if not citacao_tem_apoio(afirmacao, fonte):
                return ""
            unidades_citadas_por_bloco.add(chave_unidade(afirmacao))
            afirmacoes_validadas.append((afirmacao.strip(), fonte_id))
        else:
            # Uma citação ao final vale para a última afirmação; as anteriores
            # recebem IDs próprios pela associação textual automática acima.
            afirmacoes = unidades_afirmativas(paragrafo)
            if not afirmacoes or not citacao_tem_apoio(afirmacoes[-1], fonte):
                return ""
            unidades_citadas_por_bloco.add(chave_unidade(afirmacoes[-1]))
            afirmacoes_validadas.append((afirmacoes[-1].strip(), fonte_id))

        citados.append(fonte["fonte_id"])
        return ocorrencia.group(0)

    resposta_validada = PADRAO_FONTE.sub(validar, resposta)
    citados = list(dict.fromkeys(citados))
    corpo = PADRAO_FUNDAMENTACAO.split(resposta_validada, maxsplit=1)[0].rstrip()
    unidades = unidades_afirmativas(corpo)
    unidades_citadas = sum(
        bool(PADRAO_FONTE.search(unidade))
        or chave_unidade(unidade) in unidades_citadas_por_bloco
        for unidade in unidades
    )
    cobertura = unidades_citadas / len(unidades) if unidades else 0.0

    corpo = PADRAO_FONTE.sub("", corpo)
    corpo = re.sub(r" +([.,;:])", r"\1", corpo)
    corpo = re.sub(r"[ \t]+\n", "\n", corpo).strip()
    corpo = remover_referencias_inline(corpo)

    if not citados:
        return RESPOSTA_BASE_INSUFICIENTE, [], "BASE_INSUFICIENTE"

    if cobertura < 1.0:
        resposta_parcial = formatar_afirmacoes_parciais(
            afirmacoes_validadas,
            resultados_por_id,
            pergunta,
        )
        if not resposta_parcial:
            return RESPOSTA_BASE_INSUFICIENTE, [], "BASE_INSUFICIENTE"
        return resposta_parcial, citados, "EVIDENCIA_PARCIAL"

    situacao = "EVIDENCIA_SUFFICIENTE"
    fundamentacao = formatar_fundamentacao(citados, resultados_por_id)
    resposta_formatada = f"{corpo}\n\n{fundamentacao}" if fundamentacao else corpo
    return resposta_formatada, citados, situacao
