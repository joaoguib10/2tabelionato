"""Implementações em memória das portas da Consulta."""

import uuid
from dataclasses import dataclass, field
from uuid import UUID

from app.consulta.application.dtos import NovoRegistroConsulta
from app.consulta.application.ports import ConfiguracaoConsulta
from app.consulta.application.use_cases.realizar_consulta import RealizarConsulta
from app.consulta.domain.entidades import Conversa
from app.consulta.domain.erros import ProvedorIndisponivel
from app.consulta.domain.valores import (
    DescricaoProvedor,
    Fonte,
    RegistroConversa,
    RespostaProvedor,
)

FONTE_ID = "FONTE-22222222-2222-2222-2222-222222222222"
CONTEUDO_FONTE = (
    "Na compra e venda de imóvel, a matrícula atualizada deve ser conferida "
    "para confirmar a titularidade do vendedor."
)
RESPOSTA_CITADA = (
    "Na compra e venda de imóvel, a matrícula atualizada deve ser conferida "
    f"para confirmar a titularidade do vendedor [{FONTE_ID}]."
)


def fonte_ficticia(**alteracoes) -> Fonte:
    fonte: Fonte = {
        "fonte_id": FONTE_ID,
        "chunk_id": None,
        "documento_id": None,
        "documento": "Orientação sintética de compra e venda",
        "versao_documento": None,
        "pagina": 1,
        "localizacao": "Bloco 1",
        "posicao": 1,
        "artigo": None,
        "artigo_contexto": None,
        "capitulo": None,
        "secao": None,
        "paragrafo": None,
        "inciso": None,
        "conteudo": CONTEUDO_FONTE,
        "similaridade": 0.0,
        "natureza_fonte": "Documento institucional",
    }
    fonte.update(alteracoes)
    return fonte


@dataclass
class ProvedorFalso:
    """Faz as vezes de disponibilidade, sintetizador e File Search."""

    disponivel_: bool = True
    respostas: list[RespostaProvedor | None] = field(default_factory=list)
    falhar: bool = False
    chamadas: list[tuple[str, str]] = field(default_factory=list)

    def disponivel(self) -> bool:
        return self.disponivel_

    def _responder(self, tipo: str, pergunta: str) -> RespostaProvedor | None:
        self.chamadas.append((tipo, pergunta))
        if self.falhar:
            raise ProvedorIndisponivel("falha simulada", tipo_causa="TimeoutError")
        return self.respostas.pop(0) if self.respostas else None

    def sintetizar(self, pergunta, fontes, *, historico, texto_para_verificacao):
        return self._responder("sintese", pergunta)

    def consultar(self, pergunta, tier, *, historico, texto_para_verificacao):
        return self._responder(f"arquivos:{tier}", pergunta)


@dataclass
class BuscaFixa:
    fontes: list[Fonte] = field(default_factory=list)
    consultas: list[tuple[str, int]] = field(default_factory=list)

    def buscar(self, consulta: str, limite: int) -> list[Fonte]:
        self.consultas.append((consulta, limite))
        return list(self.fontes)


class ConversasEmMemoria:
    def __init__(self, *conversas: Conversa):
        self.conversas = {conversa.id: conversa for conversa in conversas}
        self.salvas: list[Conversa] = []

    def obter_do_usuario(self, conversa_id: UUID, usuario_id: UUID) -> Conversa | None:
        conversa = self.conversas.get(conversa_id)
        return conversa if conversa and conversa.usuario_id == usuario_id else None

    def criar(self, usuario_id: UUID, titulo: str) -> Conversa:
        conversa = Conversa(id=uuid.uuid4(), usuario_id=usuario_id, titulo=titulo)
        self.conversas[conversa.id] = conversa
        return conversa

    def salvar(self, conversa: Conversa) -> None:
        self.salvas.append(conversa)


class HistoricoEmMemoria:
    def __init__(self, registros: list[RegistroConversa] | None = None):
        self.anteriores = list(registros or [])  # do mais recente ao mais antigo
        self.registrados: list[NovoRegistroConsulta] = []

    def registros_recentes(self, conversa_id, limite):
        return self.anteriores[:limite]

    def perguntas_recentes(self, conversa_id, limite):
        return [registro.pergunta for registro in self.anteriores[:limite]]

    def registrar(self, registro: NovoRegistroConsulta) -> UUID:
        self.registrados.append(registro)
        return uuid.uuid4()


class UnidadeDeTrabalhoFalsa:
    def __init__(self):
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass


PROVEDOR_FICTICIO = DescricaoProvedor(
    nome="IA Fictícia",
    modelo="modelo-teste",
    provedor_sintese="IA Fictícia (síntese)",
    provedor_arquivos="IA Fictícia (arquivos)",
    metodo_sintese="metodo_sintese_teste",
    metodo_arquivos="metodo_arquivos_teste",
)
CONFIGURACAO = ConfiguracaoConsulta(
    provedor=PROVEDOR_FICTICIO, prompt_version="consulta.teste"
)


@dataclass
class Cenario:
    """Caso de uso montado com fakes, com acesso a cada um para as verificações."""

    provedor: ProvedorFalso = field(default_factory=ProvedorFalso)
    busca: BuscaFixa = field(default_factory=BuscaFixa)
    conversas: ConversasEmMemoria = field(default_factory=ConversasEmMemoria)
    historico: HistoricoEmMemoria = field(default_factory=HistoricoEmMemoria)
    uow: UnidadeDeTrabalhoFalsa = field(default_factory=UnidadeDeTrabalhoFalsa)

    def caso_de_uso(self) -> RealizarConsulta:
        return RealizarConsulta(
            disponibilidade=self.provedor,
            busca=self.busca,
            sintetizador=self.provedor,
            arquivos=self.provedor,
            conversas=self.conversas,
            historico=self.historico,
            uow=self.uow,
            configuracao=CONFIGURACAO,
        )
