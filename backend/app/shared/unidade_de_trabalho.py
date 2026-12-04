"""Porta de transação. Só o caso de uso confirma ou desfaz."""

from typing import Protocol


class UnidadeDeTrabalho(Protocol):
    def commit(self) -> None: ...

    def rollback(self) -> None: ...
