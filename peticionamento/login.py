"""Login no PJe TRF5 1G (SSO Keycloak) com certificado A3 + OTP, sem PJe Office.

Reproduz o fluxo validado em ../experimento-sso-certificado (ver
../DESCOBERTA-login-certificado-pjeoffice.md): o certificado assina a frase-desafio da
página de login com MD5withRSA, a assinatura é entregue em /pjeoffice-rest e o form do
Keycloak é submetido com o mesmo uuid em `pjeoffice-code`.
"""

from __future__ import annotations

import getpass
import os
import re
import sys
import time
import uuid
from html import unescape
from urllib.parse import urlencode, urljoin

import requests

import certificado

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0 Safari/537.36")

REALM = "https://sso.cloud.pje.jus.br/auth/realms/pje"
CLIENT_ID = "pje-trf5-1g"
PJE = "https://pje1g.trf5.jus.br/pje"


class LoginError(RuntimeError):
    pass


class _SessaoComPrazo(requests.Session):
    """Session com tempo limite padrão: o PJe travado não pode congelar o script."""
    PRAZO = (20, 300)   # (conexão, leitura) em segundos; uploads de até 10 MB cabem na leitura

    def request(self, method, url, **kw):
        kw.setdefault("timeout", self.PRAZO)
        return super().request(method, url, **kw)


def nova_sessao() -> requests.Session:
    s = _SessaoComPrazo()
    s.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
    return s


def _cpf_do_titular(titular: str) -> str | None:
    """Certificado ICP-Brasil de pessoa física: CN = "NOME:CPF"."""
    m = re.search(r":(\d{11})\b", titular or "")
    return m.group(1) if m else None


def _tentar(s: requests.Session, username: str, senha: str, log) -> tuple[requests.Response, str, str]:
    """Uma rodada completa: página de login, assinatura do desafio, envio do form."""
    # começa pelo PJe, como o navegador: ele cria a sessão (JSESSIONID), grava o cookie
    # OAuth_Token_Request_State e redireciona ao SSO com o state dele, que confere na volta
    r = s.get(f"{PJE}/login.seam", headers={"Accept": "text/html"})
    if r.status_code != 200 or "sso.cloud.pje.jus.br" not in r.url:
        raise LoginError(f"página de login: HTTP {r.status_code} em {r.url}")
    html = r.text
    fm = re.search(r'<form[^>]*id="?loginForm"?[^>]*action="([^"]+)"', html) or \
        re.search(r'<form[^>]*action="([^"]+)"[^>]*id="?loginForm', html)
    bt = re.search(r"autenticar\('([^']+)'\s*,\s*'([^']+)'\)", html)
    if not fm or not bt:
        raise LoginError("não reconheci a página de login (form/botão de certificado)")
    action = urljoin(r.url, unescape(fm.group(1)))
    mensagem = bt.group(2)
    # só assina um desafio com cara de desafio (a mesma chave assina documentos) e só manda
    # o form para o próprio SSO
    if not re.fullmatch(r"[\w.\-:]{1,128}", mensagem):
        raise LoginError(f"desafio de login com formato inesperado ({len(mensagem)} caracteres); não assinei")
    if not action.startswith(REALM + "/"):
        raise LoginError(f"o formulário de login aponta para fora do SSO do PJe: {action[:80]}")

    log("[login] assinando o desafio com o certificado (o token pode pedir o PIN)...")
    ass = certificado.assinar("dados", [mensagem.encode("utf-8")])
    log(f"[login] certificado: {re.sub(r'\d{11}', '***********', ass.titular)} (válido até {ass.validade})")
    s.pje_cert_thumb = ass.thumb   # a assinatura dos documentos usa o MESMO certificado
    token = str(uuid.uuid4())
    origin = "https://sso.cloud.pje.jus.br"
    r = s.post(f"{REALM}/pjeoffice-rest", json={
        "uuid": token, "mensagem": mensagem,
        "assinatura": ass.assinaturas[0], "certChain": ass.pkipath_b64,
    }, headers={"Accept": "application/json, text/plain, */*", "Origin": origin,
                "Referer": origin + "/", "versao": "2.5.16"})
    if r.status_code >= 400:
        raise LoginError(f"/pjeoffice-rest recusou a assinatura: HTTP {r.status_code} {r.text[:200]}")

    # o mesmo que o botão CERTIFICADO DIGITAL: grava o uuid em pjeoffice-code e submete o
    # form como estiver (num navegador sem senha salva, usuário e senha vão vazios)
    r = s.post(action, data={"username": username, "password": senha,
                             "pjeoffice-code": token, "phrase": ""}, allow_redirects=False)
    return r, action, ass.titular


def _ler_otp() -> str:
    """Lê o OTP numa janela (ou no terminal, com --sem-janela). Se PJE_OTP_ARQUIVO estiver
    definido, espera o código ser gravado nesse arquivo (o arquivo é apagado ao ler)."""
    arq = os.environ.get("PJE_OTP_ARQUIVO")
    if not arq:
        import janela
        if janela.disponivel():
            print("[login] informe o OTP na janela...", flush=True)
            try:
                code = janela.pedir_otp()
            except Exception as e:      # janela falhou: segue pelo terminal
                print(f"[login] a janela não abriu ({e}); use o terminal.", flush=True)
            else:
                if not code:
                    raise LoginError("login cancelado (OTP não informado)")
                return code
        return input("Código OTP (autenticador): ").strip()
    import entrada
    print(f"[login] AGUARDANDO OTP no arquivo {arq} (até 10 min)...", flush=True)
    code = entrada.esperar_arquivo(arq, lambda t: bool(re.fullmatch(r"\d{6,8}", t)))
    if not code:
        raise LoginError("OTP não informado a tempo")
    return code


def _pede_otp(r: requests.Response) -> bool:
    return r.status_code == 200 and bool(re.search(r'kc-otp-login-form|name="otp"', r.text))


def _erros(r: requests.Response) -> str:
    return " ".join(re.findall(r'(?:kc-feedback-text|alert-error|input-error)[^>]*>([^<]{3,200})',
                               r.text or ""))[:300]


def login(s: requests.Session, cpf: str | None = None, senha: str | None = None,
          otp: str | None = None, log=print) -> None:
    """Login como o botão CERTIFICADO DIGITAL. Primeiro tenta só com o certificado (usuário
    e senha vazios); se o SSO recusar, pede a senha e repete com o CPF do certificado."""
    senha = senha or os.environ.get("PJE_SENHA")
    r, action, titular = _tentar(s, "", "", log)
    ok = _pede_otp(r) or (r.status_code in (302, 303) and "code=" in r.headers.get("Location", ""))
    if not ok:
        log(f"[login] o SSO não aceitou só o certificado ({_erros(r) or f'HTTP {r.status_code}'}); "
            "vou tentar com CPF e senha.")
        cpf = re.sub(r"\D", "", cpf or os.environ.get("PJE_CPF") or _cpf_do_titular(titular)
                     or input("CPF do advogado: "))
        if not senha:
            if not sys.stdin or not sys.stdin.isatty():
                raise LoginError("o SSO exige a senha e não há terminal para digitá-la "
                                 "(rode no seu PowerShell ou defina PJE_SENHA)")
            senha = getpass.getpass("Senha do PJe: ")
        r, action, _ = _tentar(s, cpf, senha, log)
    if _pede_otp(r):
        code = otp or os.environ.get("PJE_OTP") or _ler_otp()
        om = re.search(r'<form[^>]*id="kc-otp-login-form"[^>]*action="([^"]+)"', r.text)
        r = s.post(urljoin(action, unescape(om.group(1))) if om else action,
                   data={"otp": code, "login": "Validar"}, allow_redirects=False)
    loc = r.headers.get("Location", "")
    if r.status_code not in (302, 303) or "code=" not in loc:
        raise LoginError(f"o SSO não concluiu o login (HTTP {r.status_code}). {_erros(r)}")
    r = s.get(loc, allow_redirects=True)
    if "pje1g.trf5.jus.br" not in r.url or "login" in r.url.split("?")[0].rsplit("/", 1)[-1]:
        raise LoginError(f"o PJe não abriu a sessão (parei em {r.url})")
    log("[login] sessão aberta no PJe.")
