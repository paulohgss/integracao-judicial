"""Ponte Python -> assinador.ps1 (A3 na loja do Windows) e montagem do PkiPath."""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Assinatura:
    def __init__(self, assinaturas: list[str], cadeia_der: list[bytes], titular: str, validade: str,
                 thumb: str = ""):
        self.thumb = thumb
        self.assinaturas = assinaturas
        self.cadeia_der = cadeia_der          # folha -> raiz
        self.titular = titular
        self.validade = validade

    @property
    def pkipath_b64(self) -> str:
        """CertPath 'PkiPath' (SEQUENCE DER, RAIZ -> FOLHA) em base64 — formato do signer4j."""
        return base64.b64encode(der_sequence(b"".join(reversed(self.cadeia_der)))).decode()


def der_sequence(payload: bytes) -> bytes:
    n = len(payload)
    if n < 0x80:
        head = bytes([0x30, n])
    else:
        ln = n.to_bytes((n.bit_length() + 7) // 8, "big")
        head = bytes([0x30, 0x80 | len(ln)]) + ln
    return head + payload


def assinar(modo: str, itens: list[bytes], thumb: str | None = None) -> Assinatura:
    """modo 'dados' (MD5withRSA da mensagem) ou 'hash' (DigestInfo MD5 de hash pronto)."""
    req = {"modo": modo, "itens": [base64.b64encode(i).decode() for i in itens]}
    if thumb:
        req["thumb"] = thumb
    pwsh = shutil.which("pwsh")   # caminho completo: nunca um pwsh.exe da pasta atual
    if not pwsh:
        raise RuntimeError("PowerShell 7 (pwsh) não encontrado no PATH")
    p = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-File", str(HERE / "assinador.ps1")],
        input=json.dumps(req), capture_output=True, text=True, encoding="utf-8", timeout=600,
    )
    if p.returncode != 0:
        raise RuntimeError("assinador falhou: " + (p.stderr or p.stdout).strip()[-800:])
    out = json.loads(p.stdout.strip().splitlines()[-1])
    sigs = out["assinaturas"]
    if isinstance(sigs, str):
        sigs = [sigs]
    cadeia = out["cadeia"]
    if isinstance(cadeia, str):
        cadeia = [cadeia]
    if len(sigs) != len(itens):
        raise RuntimeError(f"assinador devolveu {len(sigs)} assinaturas para {len(itens)} itens")
    if thumb and out.get("thumb", "").upper() != thumb.upper():
        raise RuntimeError("o assinador usou outro certificado que não o pedido")
    return Assinatura(sigs, [base64.b64decode(c) for c in cadeia], out.get("titular", ""),
                      out.get("validade", ""), out.get("thumb", ""))
