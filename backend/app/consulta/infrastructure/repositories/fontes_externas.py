"""Fontes institucionais sincronizadas com o índice externo e validação local das citações.

Só o escopo institucional: fontes de casos da Análise nunca são consultadas aqui.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.consulta.domain.servicos.evidencias import (
    hash_fonte,
    termos_chave_fonte,
    trecho_comprovado,
)
from app.consulta.domain.valores import Fonte
from app.consulta.infrastructure.repositories.elegibilidade import (
    documento_elegivel_consulta,
)
from app.models import (
    ConsultaRevisao,
    Documento,
    DocumentoChunk,
    DocumentoPagina,
    IAExternaFonte,
    IAExternaStore,
)

ESCOPO_INSTITUCIONAL = "INSTITUCIONAL"
TIERS_INSTITUCIONAIS = frozenset({"ENTENDIMENTO", "REVISAO", "DOCUMENTOS"})
CLASSIFICACOES_PUBLICAS = ("PUBLICO", "SINTETICO")


def _nivel_da_fonte(documento: Documento) -> str:
    return "ENTENDIMENTO" if documento.tipo == "ENTENDIMENTO" else "DOCUMENTOS"


@dataclass(frozen=True)
class CitacaoRemota:
    """Citação devolvida por um provedor, já traduzida do formato dele."""

    arquivo: str
    documento_uri: str
    trecho: str
    texto_resposta: str  # resposta do provedor no momento da citação


class SqlAlchemyFontesExternas:
    def __init__(self, sessao: Session):
        self._sessao = sessao

    def _indexadas(self, tiers: frozenset[str]):
        return self._sessao.query(IAExternaFonte).filter(
            IAExternaFonte.escopo == ESCOPO_INSTITUCIONAL,
            IAExternaFonte.tier.in_(tiers),
            IAExternaFonte.status == "INDEXADO",
            IAExternaFonte.classificacao.in_(set(CLASSIFICACOES_PUBLICAS)),
        )

    def ha_fontes_indexadas(self, tiers: frozenset[str]) -> bool:
        return self._indexadas(tiers).first() is not None

    def store_remoto_ativo(self) -> str | None:
        """Nome do índice remoto institucional, criando o registro local se faltar."""
        store = (
            self._sessao.query(IAExternaStore)
            .filter(
                IAExternaStore.escopo == ESCOPO_INSTITUCIONAL,
                IAExternaStore.caso_id == "global",
            )
            .order_by(IAExternaStore.created_at.asc())
            .first()
        )
        if store is None:
            store = IAExternaStore(
                escopo=ESCOPO_INSTITUCIONAL, caso_id="global", status="PENDENTE"
            )
            self._sessao.add(store)
            self._sessao.flush()
        if not store.nome_remoto or store.status != "ATIVO":
            return None
        return store.nome_remoto

    def validar_citacoes(
        self, citacoes: list[CitacaoRemota], tiers: frozenset[str], pergunta: str
    ) -> list[Fonte]:
        """Mantém só as citações cujo trecho existe na versão local ainda válida."""
        candidatas: dict[str, IAExternaFonte] = {}
        for fonte in self._indexadas(tiers).all():
            candidatas[fonte.nome_remoto] = fonte
            if fonte.documento_remoto:
                candidatas[fonte.documento_remoto] = fonte

        fontes_validas: dict[str, Fonte] = {}
        for citacao in citacoes:
            fonte = candidatas.get(citacao.arquivo)
            if fonte is None:
                fonte = candidatas.get(citacao.documento_uri)
            if fonte is None or not citacao.trecho:
                continue
            valida = self._fonte_valida(
                fonte, citacao.trecho, pergunta, citacao.texto_resposta
            )
            if valida is not None:
                fontes_validas[valida["fonte_id"]] = valida
        return list(fontes_validas.values())

    def _fonte_valida(
        self, fonte: IAExternaFonte, trecho: str, pergunta: str, texto_resposta: str
    ) -> Fonte | None:
        atual = self._conteudo_atual(fonte)
        if atual is None or atual[1] != fonte.versao_hash:
            return None
        texto_indexado = self._texto_indexado(fonte, atual[0])
        if not (
            trecho_comprovado(atual[0], trecho)
            or trecho_comprovado(texto_indexado, trecho)
        ):
            return None
        if fonte.tipo_fonte == "DOCUMENTO" and fonte.documento_id:
            return self._fonte_documento(fonte, trecho, pergunta, texto_resposta)
        if fonte.tipo_fonte == "REVISAO":
            return self._como_fonte(
                fonte,
                titulo="Resposta revisada pelo ADMIN",
                versao=None,
                documento_id=None,
                chunk_id=None,
                artigo=None,
                conteudo=trecho,
            )
        return None

    def _fonte_documento(
        self, fonte: IAExternaFonte, trecho: str, pergunta: str, texto_resposta: str
    ) -> Fonte | None:
        documento = self._sessao.get(Documento, fonte.documento_id)
        if documento is None:
            return None
        chunk = self._chunk_mais_relevante(
            documento.id, fonte.pagina, trecho, pergunta, texto_resposta
        )
        artigo = (
            chunk.artigo
            if chunk
            else self._artigo_confirmado_da_pagina(documento.id, fonte.pagina)
        )
        return self._como_fonte(
            fonte,
            titulo=documento.titulo,
            versao=documento.versao,
            documento_id=str(documento.id),
            chunk_id=str(chunk.id) if chunk else None,
            artigo=artigo,
            conteudo=chunk.conteudo if chunk else trecho,
        )

    @staticmethod
    def _como_fonte(
        fonte: IAExternaFonte,
        *,
        titulo: str,
        versao: str | None,
        documento_id: str | None,
        chunk_id: str | None,
        artigo: str | None,
        conteudo: str,
    ) -> Fonte:
        return {
            "fonte_id": f"FONTE-{fonte.id}",
            "chunk_id": chunk_id,
            "documento_id": documento_id,
            "documento": titulo,
            "versao_documento": versao,
            "pagina": fonte.pagina,
            "localizacao": fonte.localizacao,
            "posicao": 1,
            "artigo": artigo,
            "artigo_contexto": artigo,
            "capitulo": None,
            "secao": None,
            "paragrafo": None,
            "inciso": None,
            "conteudo": conteudo,
            "similaridade": 0.0,
            "natureza_fonte": (
                "Resposta humana revisada pelo ADMIN"
                if fonte.tipo_fonte == "REVISAO"
                else "Documento institucional liberado externamente"
            ),
        }

    def _conteudo_atual(self, fonte: IAExternaFonte) -> tuple[str, str] | None:
        """Texto local vigente da fonte e o hash da versão, ou None se não vale mais."""
        if fonte.tipo_fonte == "DOCUMENTO" and fonte.documento_id:
            return self._conteudo_documento(fonte)
        if fonte.tipo_fonte == "REVISAO" and fonte.revisao_id:
            revisao = self._sessao.get(ConsultaRevisao, fonte.revisao_id)
            if (
                revisao is None
                or revisao.status not in {"RESPONDIDA", "ENCERRADA"}
                or not revisao.resposta_humana
            ):
                return None
            return revisao.resposta_humana, hash_fonte(
                revisao.resposta_humana, f"revisao:{revisao.id}"
            )
        return None

    def _conteudo_documento(self, fonte: IAExternaFonte) -> tuple[str, str] | None:
        documento = self._sessao.get(Documento, fonte.documento_id)
        if (
            documento is None
            or documento.liberacao_externa not in set(CLASSIFICACOES_PUBLICAS)
            or not documento_elegivel_consulta(documento)
            or _nivel_da_fonte(documento) != fonte.tier
        ):
            return None
        pagina = (
            self._sessao.query(DocumentoPagina)
            .filter(
                DocumentoPagina.documento_id == documento.id,
                DocumentoPagina.pagina == fonte.pagina,
            )
            .first()
        )
        if pagina is None:
            return None
        metadado = "|".join(
            (
                str(documento.id),
                str(documento.versao or ""),
                documento.tipo,
                str(pagina.pagina),
            )
        )
        return pagina.conteudo, hash_fonte(pagina.conteudo, metadado)

    def _texto_indexado(self, fonte: IAExternaFonte, texto: str) -> str:
        """Texto como foi enviado ao índice: página com cabeçalho do documento."""
        if fonte.tipo_fonte != "DOCUMENTO" or not fonte.documento_id:
            return texto
        documento = self._sessao.get(Documento, fonte.documento_id)
        if documento is None:
            return texto
        categoria = (
            "Norma jurídica primária"
            if documento.tipo in {"NORMA", "LEGISLACAO"}
            else "Material institucional complementar"
        )
        return (
            f"DOCUMENTO: {documento.titulo}\n"
            f"CATEGORIA DO MATERIAL: {documento.tipo} — {categoria}\n"
            f"VERSÃO: {documento.versao or 'não informada'}\n"
            f"PÁGINA: {fonte.pagina or 'não informada'}\n\n"
            f"TEXTO EXTRAÍDO DA PÁGINA:\n{texto}"
        )

    def _chunk_mais_relevante(
        self,
        documento_id: uuid.UUID,
        pagina: int | None,
        trecho: str,
        pergunta: str,
        resposta: str,
    ) -> DocumentoChunk | None:
        if pagina is None:
            return None
        chunks = (
            self._sessao.query(DocumentoChunk)
            .filter(
                DocumentoChunk.documento_id == documento_id,
                DocumentoChunk.pagina == pagina,
                DocumentoChunk.artigo_confirmado.is_(True),
            )
            .all()
        )
        termos_alvo = termos_chave_fonte(f"{pergunta} {resposta}")
        termos_trecho = termos_chave_fonte(trecho)
        candidatos = []
        for chunk in chunks:
            termos_chunk = termos_chave_fonte(chunk.conteudo)
            apoio_no_trecho = len(termos_chunk & termos_trecho)
            relevancia = len(termos_chunk & termos_alvo)
            if apoio_no_trecho >= 2 and relevancia >= 2:
                candidatos.append((relevancia, apoio_no_trecho, chunk))
        candidatos.sort(key=lambda item: (item[0], item[1]), reverse=True)
        if not candidatos:
            return None
        if len(candidatos) > 1 and candidatos[0][:2] == candidatos[1][:2]:
            return None
        return candidatos[0][2]

    def _artigo_confirmado_da_pagina(
        self, documento_id: uuid.UUID, pagina: int | None
    ) -> str | None:
        artigos = {
            artigo
            for (artigo,) in (
                self._sessao.query(DocumentoChunk.artigo)
                .filter(
                    DocumentoChunk.documento_id == documento_id,
                    DocumentoChunk.pagina == pagina,
                    DocumentoChunk.artigo_confirmado.is_(True),
                    DocumentoChunk.artigo.is_not(None),
                )
                .distinct()
                .all()
            )
        }
        # Uma página pode conter vários artigos. Não atribuímos ao documento inteiro
        # o primeiro artigo da página; a citação específica é resolvida pelo chunk.
        return next(iter(artigos)) if len(artigos) == 1 else None
