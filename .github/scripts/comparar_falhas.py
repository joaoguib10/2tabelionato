"""Compara as falhas da suíte com a lista de falhas conhecidas.

A suíte legada tem falhas anteriores à refatoração (ver
docs/arquitetura/BACKEND_TESTES.md). Este script falha apenas quando surge uma
falha nova; falhas conhecidas que passaram a funcionar são avisadas para que a
lista seja atualizada.

Uso: python comparar_falhas.py <junit.xml> <falhas_conhecidas.txt>
"""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def falhas_do_junit(caminho: str) -> set[str]:
    raiz = ET.parse(caminho).getroot()
    return {
        f"{caso.get('classname')}::{caso.get('name')}"
        for caso in raiz.iter("testcase")
        if caso.find("failure") is not None or caso.find("error") is not None
    }


def falhas_conhecidas(caminho: str) -> set[str]:
    linhas = Path(caminho).read_text(encoding="utf-8").splitlines()
    return {linha.strip() for linha in linhas if linha.strip() and not linha.startswith("#")}


def main() -> int:
    atuais = falhas_do_junit(sys.argv[1])
    conhecidas = falhas_conhecidas(sys.argv[2])
    novas = sorted(atuais - conhecidas)
    corrigidas = sorted(conhecidas - atuais)

    print(f"Falhas na execução: {len(atuais)} | conhecidas: {len(conhecidas)}")
    for teste in corrigidas:
        print(f"::notice title=Falha conhecida corrigida::{teste} passou; remova-o de {sys.argv[2]}")
    for teste in novas:
        print(f"::error title=Falha nova::{teste}")
    if novas:
        print(f"{len(novas)} falha(s) nova(s) em relação à linha de base.")
        return 1
    print("Nenhuma falha nova em relação à linha de base.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
