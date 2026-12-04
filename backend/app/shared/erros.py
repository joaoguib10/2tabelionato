"""Erros de negócio. Casos de uso e domínio lançam estes erros, nunca HTTPException."""


class ErroDominio(Exception):
    """Base de todo erro de negócio; a mensagem é segura para exibir ao usuário."""


class RecursoNaoEncontrado(ErroDominio):
    pass


class ConflitoDeEstado(ErroDominio):
    pass


class AcessoNegado(ErroDominio):
    pass


class NaoAutenticado(ErroDominio):
    pass


class RegraViolada(ErroDominio):
    pass


class ServicoExternoIndisponivel(ErroDominio):
    """Falha de um serviço fora do processo (provedor de IA, busca, OCR...)."""

    def __init__(self, mensagem: str, *, tipo_causa: str | None = None):
        super().__init__(mensagem)
        self.tipo_causa = tipo_causa
