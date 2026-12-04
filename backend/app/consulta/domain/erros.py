"""Erros de negócio da Consulta."""

from uuid import UUID

from app.shared.erros import RecursoNaoEncontrado, ServicoExternoIndisponivel


class ConversaNaoEncontrada(RecursoNaoEncontrado):
    def __init__(self, conversa_id: UUID):
        super().__init__("Conversa não encontrada.")
        self.conversa_id = conversa_id


class ProvedorIndisponivel(ServicoExternoIndisponivel):
    """O provedor de IA ou a busca institucional não concluiu a chamada."""
