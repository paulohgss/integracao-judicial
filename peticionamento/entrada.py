"""Entrada por arquivo (para rodar sem terminal interativo): OTP e confirmação do protocolo.

Regras de segurança:
- o arquivo que já existir quando a espera começa é APAGADO (nunca vale resposta antiga);
- só vale arquivo modificado depois do início da espera;
- lê UTF-8, UTF-8 com BOM e UTF-16 (o PowerShell 5 grava `"x" > arq` em UTF-16);
- arquivo ainda em uso por quem escreve (PermissionError) é tentado de novo.
"""

from __future__ import annotations

import os
import time
from typing import Callable


def ler_texto(caminho: str) -> str:
    b = open(caminho, "rb").read()
    if b.startswith((b"\xff\xfe", b"\xfe\xff")):
        t = b.decode("utf-16")
    else:
        t = b.decode("utf-8-sig", errors="replace")
    return t.replace("﻿", "").strip()


def esperar_arquivo(caminho: str, valido: Callable[[str], bool], prazo_s: int = 600,
                    log: Callable[[str], None] = print) -> str | None:
    """Espera ``caminho`` aparecer com um conteúdo aceito por ``valido``. Devolve o conteúdo
    (e apaga o arquivo) ou None se o prazo acabar."""
    try:
        os.remove(caminho)
    except FileNotFoundError:
        pass
    inicio = time.time()
    fim = inicio + prazo_s
    while time.time() < fim:
        try:
            if os.path.exists(caminho) and os.path.getmtime(caminho) >= inicio - 1:
                conteudo = ler_texto(caminho)
                if not conteudo:          # quem escreve ainda não terminou
                    time.sleep(0.5)
                    continue
                os.remove(caminho)
                if valido(conteudo):
                    return conteudo
                log(f"[entrada] conteúdo não aceito em {caminho}; aguardando de novo")
        except PermissionError:           # arquivo ainda aberto por quem escreve
            pass
        time.sleep(0.5)
    return None
