"""Mini-cliente A4J (RichFaces 3.3 / JSF 1.2 / Seam) para o PJe 1G.

Faz por HTTP o que o navegador faz em cada clique da tela:

  1. mantém o DOM atual da página (lxml);
  2. lê, do próprio HTML, as chamadas ``A4J.AJAX.Submit(...)`` (botões, combos,
     abas, ``a4j:jsFunction``) — assim nenhum id ``j_id####`` fica fixo no código;
  3. serializa o formulário como o A4J serializa, posta, e aplica a resposta
     parcial (``Ajax-Update-Ids``) no DOM, como o navegador faria;
  4. executa os ``oncomplete`` que disparam outras chamadas A4J (jsFunctions).

Sem dependências além de ``requests`` e ``lxml``.
"""

from __future__ import annotations

import html as htmlmod
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Iterable
from urllib.parse import urljoin

from lxml import etree
from lxml import html as LH

NOSEL = "org.jboss.seam.ui.NoSelectionConverter.noSelectionValue"


class A4JError(RuntimeError):
    pass


# ── utilidades ──────────────────────────────────────────────────────────────

def norm(s: str) -> str:
    """Normaliza texto para comparação: sem acento, minúsculo, espaços simples."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def js_unescape(s: str) -> str:
    s = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    return s.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def _match_brace(s: str, i: int) -> int:
    """s[i] em '{[(' -> índice do fechamento correspondente. Respeita strings JS (com escapes)
    e comentários // e /* */. -1 se não fechar."""
    abre, fecha = "{[(", "}])"
    depth, q, k = 0, None, i
    n = len(s)
    while k < n:
        c = s[k]
        if q:
            if c == "\\":
                k += 2
                continue
            if c == q:
                q = None
        elif c in "'\"":
            q = c
        elif c == "/" and k + 1 < n and s[k + 1] == "/":
            e = s.find("\n", k)
            k = n if e < 0 else e
            continue
        elif c == "/" and k + 1 < n and s[k + 1] == "*":
            e = s.find("*/", k + 2)
            k = n if e < 0 else e + 2
            continue
        elif c in abre:
            depth += 1
        elif c in fecha:
            depth -= 1
            if depth == 0:
                return k
        k += 1
    return -1


def _membros(obj: str) -> dict[str, str]:
    """Membros de 1º nível de um literal de objeto JS ('{...}'): chave -> texto do valor.
    Valores aninhados (funções, objetos) são pulados inteiros, então um 'parameters' dentro
    de um oncomplete não se confunde com o da chamada."""
    out: dict[str, str] = {}
    k, n = 1, len(obj) - 1
    while k < n:
        m = re.compile(r"\s*,?\s*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"|([A-Za-z_$][\w$]*))\s*:\s*").match(obj, k)
        if not m:
            break
        chave = m.group(1) if m.group(1) is not None else (m.group(2) if m.group(2) is not None else m.group(3))
        v = m.end()
        e = v
        while e < n:                      # valor vai até a próxima vírgula de 1º nível
            c = obj[e]
            if c in "{[(":
                f = _match_brace(obj, e)
                if f < 0:
                    return out
                e = f + 1
                continue
            if c in "'\"":
                q, e = c, e + 1
                while e < n and obj[e] != q:
                    e += 2 if obj[e] == "\\" else 1
                e += 1
                continue
            if c == ",":
                break
            e += 1
        out[js_unescape(chave)] = obj[v:e].strip()
        k = e
    return out


def _literal(v: str | None) -> str | None:
    """Valor JS literal de string ('x' ou "x") -> str; outra expressão -> None."""
    if v and len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return js_unescape(v[1:-1])
    return None


def text_of(el) -> str:
    return re.sub(r"\s+", " ", el.text_content() if el is not None else "").strip()


# ── chamadas A4J extraídas do HTML ─────────────────────────────────────────

@dataclass
class A4JCall:
    form_id: str | None
    params: dict
    container: str | None = None
    action_url: str | None = None
    oncomplete: str = ""
    similarity: str = ""
    owner_id: str | None = None       # elemento que dispara (onclick/onchange)
    owner_event: str | None = None
    jsfunction: str | None = None     # nome do a4j:jsFunction, se for o caso
    context: str = ""                 # trecho de texto antes da chamada
    nao_literais: list = field(default_factory=list)   # parâmetros com valor calculado em JS

    @property
    def trigger(self) -> str:
        """Primeiro parâmetro cujo nome == valor (o id do componente que dispara)."""
        for k, v in self.params.items():
            if k == v and k != "ajaxSingle":
                return k
        return self.similarity


_SUBMIT = re.compile(r"A4J\.AJAX\.Submit\(\s*(null|'([^']*)')\s*,\s*(?:event|null)\s*,\s*\{")
_SUBMIT_ESC = re.compile(r"A4J\.AJAX\.Submit\(\s*\\'")


def _desescapar_um_nivel(s: str) -> str:
    return s.replace("\\\\", "\x00").replace("\\'", "'").replace('\\"', '"').replace("\x00", "\\")


def parse_calls(js: str, owner_id=None, owner_event=None) -> list[A4JCall]:
    out = _parse_calls(js, owner_id, owner_event)
    # chamadas embutidas em strings JS (ex.: inputSlider: "...Submit(\'form\',...)"): só esse
    # trecho é des-escapado um nível, sem mexer nas demais chamadas
    for m in _SUBMIT_ESC.finditer(js):
        fim = js.find("A4J.AJAX.Submit(", m.end())
        trecho = _desescapar_um_nivel(js[m.start(): fim if fim > 0 else len(js)])
        out += _parse_calls(trecho, owner_id, owner_event, prefixo=js[max(0, m.start() - 300):m.start()])[:1]
    return out


def _parse_calls(js: str, owner_id=None, owner_event=None, prefixo: str = "") -> list[A4JCall]:
    out = []
    for m in _SUBMIT.finditer(js):
        ob = m.end() - 1
        cb = _match_brace(js, ob)
        if cb < 0:
            log_a4j(f"[a4j] chamada A4J.AJAX.Submit ilegível (chaves não fecham) perto de: "
                    f"{js[m.start():m.start() + 80]!r}")
            continue
        membros = _membros(js[ob:cb + 1])
        params, nao_literais = {}, []
        if membros.get("parameters", "").startswith("{"):
            for k, v in _membros(membros["parameters"]).items():
                lit = _literal(v)
                if lit is None:
                    nao_literais.append(k)
                else:
                    params[k] = lit
        onc = ""
        om = re.match(r"function\s*\([^)]*\)\s*\{", membros.get("oncomplete", ""))
        if om:
            corpo = membros["oncomplete"]
            onc = corpo[om.end():_match_brace(corpo, om.end() - 1)]
        before = (prefixo + js[:m.start()])[-300:]
        jf = re.search(r"([A-Za-z_]\w*)\s*=\s*function\s*\([^)]*\)\s*\{\s*$", before)
        out.append(A4JCall(
            form_id=m.group(2), params=params, container=_literal(membros.get("containerId")),
            action_url=_literal(membros.get("actionUrl")), oncomplete=onc,
            similarity=_literal(membros.get("similarityGroupingId")) or "",
            owner_id=owner_id, owner_event=owner_event,
            jsfunction=jf.group(1) if jf else None, context=before,
            nao_literais=nao_literais,
        ))
    return out


def log_a4j(msg: str):
    print(msg, flush=True)


# ── resultado de um postback ───────────────────────────────────────────────

@dataclass
class AjaxResult:
    status: int
    update_ids: list = field(default_factory=list)
    data: str | None = None
    oncomplete: str | None = None
    messages: list = field(default_factory=list)
    redirect: str | None = None
    raw: str = ""


# ── a página ────────────────────────────────────────────────────────────────

class Page:
    """Estado de uma página JSF + transporte HTTP (``requests.Session`` ou dublê)."""

    EVENT_ATTRS = ("onclick", "onchange", "onblur", "onkeyup", "onsubmit", "onselect")

    def __init__(self, http, log: Callable[[str], None] = print):
        self.http = http
        self.log = log
        self.url: str | None = None
        self.doc = None
        self.history: list[tuple[str, AjaxResult]] = []
        self.special_js: dict[str, Callable[[Page], None]] = {
            "fecharVinculacaoParteProcesso": _js_fechar_vinculacao_parte,
            "fecharVinculacaoRepresentanteProcesso":
                lambda p: p.call_jsfunction("resetVinculacaoRepresentanteProcesso", optional=True),
            "fecharVinculacaoOutrosParticipantes":
                lambda p: p.call_jsfunction("resetarParticipantes", optional=True),
        }
        self._js_depth = 0

    # carga de página inteira -------------------------------------------------
    def load(self, url: str):
        r = self.http.get(url, allow_redirects=True)
        if r.status_code != 200:
            raise A4JError(f"GET {url} -> HTTP {r.status_code}")
        if "/auth/realms/" in r.url or "openid-connect" in r.url:
            raise A4JError("o PJe mandou para a tela de login (sessão expirada?)")
        self._set_page(r.url, r.text)
        return r

    def _set_page(self, url: str, text: str):
        self.url = url
        self.doc = LH.fromstring(_strip_xml_decl(text))
        _anotar_forms(self.doc)
        if "errorUnexpected" in url or "/errorUnexpected" in (text[:3000] if text else ""):
            raise A4JError(f"o PJe devolveu a página de erro inesperado ({url})")

    # DOM ---------------------------------------------------------------------
    def el(self, id_: str):
        r = self.doc.xpath("//*[@id=$i]", i=id_)
        return r[0] if r else None

    def els(self, xpath: str, **kw):
        return self.doc.xpath(xpath, **kw)

    def by_name(self, name: str):
        r = self.doc.xpath("//*[@name=$n]", n=name)
        return r

    def find_id(self, suffix: str, within=None) -> str:
        """Id de elemento que termina com ``suffix`` (ex.: ':tipoDoc')."""
        root = within if within is not None else self.doc
        r = root.xpath(".//*[@id and substring(@id, string-length(@id) - string-length($s) + 1) = $s]",
                       s=suffix)
        if not r:
            raise A4JError(f"elemento com id terminando em '{suffix}' não encontrado")
        ids = list(dict.fromkeys(e.get("id") for e in r))
        if len(ids) > 1:
            raise A4JError(f"mais de um elemento com id terminando em '{suffix}': {ids[:4]}")
        return ids[0]

    def text(self) -> str:
        return LH.tostring(self.doc, encoding="unicode")

    # leitura/escrita de campos ---------------------------------------------
    def set(self, name: str, value: str):
        els = self.by_name(name) or ([self.el(name)] if self.el(name) is not None else [])
        if not els:
            raise A4JError(f"campo '{name}' não existe na página")
        e = els[0]
        tag, typ = e.tag.lower(), (e.get("type") or "text").lower()
        if tag == "select":
            ok = False
            for o in e.iter("option"):
                if o.get("value") == value:
                    o.set("selected", "selected")
                    ok = True
                elif "selected" in o.attrib:
                    del o.attrib["selected"]
            if not ok:
                raise A4JError(f"opção '{value}' inexistente em '{name}'")
        elif typ == "checkbox" and len(els) == 1 and e.get("value") in (None, ""):
            if value in ("on", "true", True):           # h:selectBooleanCheckbox
                e.set("checked", "checked")
            elif value in ("", "off", "false", False):
                e.attrib.pop("checked", None)
            else:
                raise A4JError(f"valor '{value}' inválido para a caixa '{name}' (use 'on' ou '')")
        elif typ in ("radio", "checkbox"):
            hit = False
            for x in els:
                if x.get("value") == value:
                    x.set("checked", "checked")
                    hit = True
                elif typ == "radio" and "checked" in x.attrib:
                    del x.attrib["checked"]
            if not hit:
                raise A4JError(f"valor '{value}' inexistente no rádio '{name}'")
        elif tag == "textarea":
            e.text = value
        else:
            e.set("value", value)

    def options(self, name: str) -> list[tuple[str, str]]:
        els = self.by_name(name)
        if not els or els[0].tag.lower() != "select":
            raise A4JError(f"select '{name}' não encontrado")
        return [(o.get("value"), text_of(o)) for o in els[0].iter("option")]

    def select_label(self, name: str, label: str, mode: str = "exact") -> str:
        """Seleciona pelo texto visível (sem acento/caixa). Devolve o value."""
        want = norm(label)
        opts = self.options(name)
        for v, t in opts:
            nt = norm(t)
            if (mode == "exact" and nt == want) or (mode == "contains" and want in nt) or \
               (mode == "startswith" and nt.startswith(want)):
                self.set(name, v)
                return v
        raise A4JError(f"'{label}' não está entre as opções de '{name}': "
                       + "; ".join(t for _, t in opts[:60]))

    def value(self, name: str) -> str | None:
        els = self.by_name(name)
        if not els:
            return None
        e = els[0]
        if e.tag.lower() == "select":
            return _sel_value(e)
        if (e.get("type") or "").lower() in ("radio", "checkbox"):
            chk = [x.get("value") for x in els if "checked" in x.attrib]
            return chk[0] if chk else None
        return e.get("value")

    def set_and_fire(self, name: str, value: str, trigger: str, label=None):
        """Muda um campo e dispara o seu a4j:support — só se o valor mudou de fato."""
        if self.value(name) == value:
            return None
        if not self.has_call(trigger=trigger):
            raise A4JError(f"'{name}' mudaria sem avisar o servidor: chamada '{trigger}' não existe")
        self.set(name, value)
        return self.fire(trigger=trigger, label=label or name)

    def form_fields(self, form_id: str) -> list[tuple[str, str]]:
        """Serializa o form como o A4J (form.elements, sem botões; inclui disabled)."""
        form = self.el(form_id)
        if form is None:
            raise A4JError(f"form '{form_id}' não está na página")
        out = []
        proprios = {f"{form_id}:_link_hidden_", f"{form_id}:j_idcl"}  # o A4J não envia
        for e in self.doc.xpath("//*[@data-a4j-dono=$f]", f=form_id):
            name = e.get("name")
            if not name or name in proprios:
                continue
            tag = e.tag.lower()
            typ = (e.get("type") or "text").lower()
            if tag == "button":
                continue
            if tag == "input":
                if typ in ("submit", "button", "reset", "image"):
                    continue
                if typ in ("checkbox", "radio") and "checked" not in e.attrib:
                    continue
                if typ == "file":
                    out.append((name, ""))
                    continue
                v = e.get("value")
                out.append((name, (v or "on") if typ == "checkbox" else (v or "")))
            elif tag == "select":
                if "multiple" in e.attrib:
                    out += [(name, _opt_value(o)) for o in e.iter("option") if "selected" in o.attrib]
                elif next(e.iter("option"), None) is not None:   # sem opções: o A4J não envia
                    out.append((name, _sel_value(e)))
            else:
                t = e.text or ""
                out.append((name, t[1:] if t.startswith("\n") else t))
        return out

    def form_fields_dropzone(self, form_id: str) -> list[tuple[str, str]]:
        """Serialização do Dropzone 3.8.5: input/textarea/select/button, inclui botões."""
        out = []
        for e in self.doc.xpath("//*[@data-a4j-dono=$f]", f=form_id):
            name = e.get("name")
            if not name:
                continue
            typ = (e.get("type") or "").lower()
            if typ in ("checkbox", "radio") and "checked" not in e.attrib:
                continue
            if typ == "file":
                out.append((name, ""))
                continue
            if e.tag.lower() == "select":
                out.append((name, _sel_value(e)))
            elif e.tag.lower() == "textarea":
                out.append((name, e.text or ""))
            else:
                out.append((name, e.get("value", "")))
        return out

    def viewstate(self) -> str:
        r = self.doc.xpath("//input[@name='javax.faces.ViewState']/@value")
        if not r:
            raise A4JError("javax.faces.ViewState ausente")
        return r[-1]

    # descoberta de chamadas ---------------------------------------------------
    def calls(self) -> list[A4JCall]:
        out = []
        for e in self.doc.iter():
            if not isinstance(e.tag, str):
                continue
            for a in self.EVENT_ATTRS:
                v = e.get(a)
                if v and "A4J.AJAX.Submit" in v:
                    out += parse_calls(v, e.get("id"), a)
            if e.tag.lower() == "script" and e.text and "A4J.AJAX.Submit" in e.text:
                out += parse_calls(e.text, e.get("id"), "script")
        return out

    def call_for(self, *, trigger=None, owner=None, event=None, jsfunction=None,
                 context=None, pred=None) -> A4JCall:
        cands = []
        for c in self.calls():
            if trigger and c.trigger != trigger and trigger not in c.params:
                continue
            if owner and c.owner_id != owner:
                continue
            if event and c.owner_event != event:
                continue
            if jsfunction and c.jsfunction != jsfunction:
                continue
            if context and context not in c.context:
                continue
            if pred and not pred(c):
                continue
            cands.append(c)
        if not cands:
            raise A4JError(f"chamada A4J não encontrada (trigger={trigger} owner={owner} "
                           f"event={event} jsfunction={jsfunction} context={context})")
        with_form = [c for c in cands if c.form_id] or cands
        distintas = {(c.form_id, tuple(sorted(c.params.items())), c.container) for c in with_form}
        if len(distintas) > 1:
            raise A4JError(f"chamada A4J ambígua (trigger={trigger} owner={owner} jsfunction={jsfunction}): "
                           f"{len(distintas)} versões diferentes na página")
        return with_form[-1]

    def _form_efetivo(self, call: A4JCall) -> str | None:
        """Como o A4J: getElementById(form); se não é um <form> válido, locateForm(event.target)."""
        f = self.el(call.form_id) if call.form_id else None
        if f is not None and f.tag.lower() == "form" and not f.get("data-a4j-ignorado"):
            return call.form_id
        dono = self.el(call.owner_id) if call.owner_id else None
        if dono is not None:
            alvo = dono.get("data-a4j-dono") or dono.get("data-a4j-ctx")
            if alvo:
                return alvo
        if call.form_id:
            raise A4JError(f"o form '{call.form_id}' da chamada não está na página")
        return None

    def has_call(self, **kw) -> bool:
        try:
            self.call_for(**kw)
            return True
        except A4JError:
            return False

    # disparos -----------------------------------------------------------------
    def fire(self, *, overrides: dict | None = None, auto_js=True, label=None, **find) -> AjaxResult:
        call = self.call_for(**find)
        return self.submit(call, overrides=overrides, auto_js=auto_js, label=label)

    def call_jsfunction(self, name: str, optional=False, auto_js=True) -> AjaxResult | None:
        try:
            call = self.call_for(jsfunction=name)
        except A4JError:
            if optional:
                return None
            raise
        return self.submit(call, auto_js=auto_js, label=name)

    def build_request(self, call: A4JCall, overrides: dict | None = None):
        data: list[tuple[str, str]] = [("AJAXREQUEST", call.container or "_viewRoot")]
        form_id = self._form_efetivo(call)
        if form_id:
            data += _query_a4j(self.form_fields(form_id))
            form = self.el(form_id)
            action = call.action_url or form.get("action")
        else:
            data.append(("javax.faces.ViewState", self.viewstate()))
            action = call.action_url or self.url
        if overrides:
            keys = set(overrides)
            data = [(k, v) for k, v in data if k not in keys] + list(overrides.items())
        for k, v in call.params.items():
            data = [(a, b) for a, b in data if a != k]
            data.append((k, v))
        data.append(("AJAX:EVENTS_COUNT", "1"))
        return urljoin(self.url, action), data

    def submit(self, call: A4JCall, overrides=None, auto_js=True, label=None) -> AjaxResult:
        url, data = self.build_request(call, overrides)
        r = self.http.post(url, data=data, headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Referer": self.url or url,
        }, allow_redirects=False)
        res = self.apply_response(r)
        self.history.append((label or call.trigger, res))
        if res.redirect:
            return res
        if auto_js:
            js = res.oncomplete if res.oncomplete is not None else call.oncomplete
            self.run_js(js or "")
        return res

    def apply_response(self, r) -> AjaxResult:
        text = r.text if hasattr(r, "text") else r["text"]
        status = r.status_code if hasattr(r, "status_code") else r["status"]
        res = AjaxResult(status=status, raw=text)
        if status in (301, 302, 303):
            loc = r.headers.get("Location", "")
            if "errorUnexpected" in loc:
                raise A4JError(f"o PJe redirecionou para a página de erro ({loc})")
            res.redirect = loc
            self.load(urljoin(self.url, loc))
            return res
        if status != 200:
            raise A4JError(f"POST -> HTTP {status}")
        kind = re.search(r'name="Ajax-Response" content="([^"]*)"', text) or \
            re.search(r'content="([^"]*)"\s+name="Ajax-Response"', text) or \
            re.search(r'id="Ajax-Response"[^>]*content="([^"]*)"', text)
        if kind and kind.group(1) == "redirect":
            loc = re.search(r'<meta name="Location" content="([^"]*)"', text)
            res.redirect = htmlmod.unescape(loc.group(1)) if loc else self.url
            self.load(urljoin(self.url, res.redirect))
            return res
        if not kind:
            raise A4JError("resposta não é A4J (sessão expirada ou página de erro?)")
        ids = re.search(r'name="Ajax-Update-Ids" content="([^"]*)"', text)
        res.update_ids = [i for i in (ids.group(1).split(",") if ids else []) if i]
        d = re.search(r'<span id="_ajax:data">(.*?)</span>', text, re.S)
        if d:
            res.data = re.sub(r"^\s*<!\[CDATA\[\s*'?|'?\s*\]\]>\s*$", "", d.group(1).strip()).strip()
        oc = re.search(r'<span id="org.ajax4jsf.oncomplete">(.*?)</span>', text, re.S)
        if oc:
            res.oncomplete = htmlmod.unescape(oc.group(1))
        vs = re.search(r'id="javax.faces.ViewState" value="([^"]*)"', text)
        if res.update_ids:
            rdoc = _parse_parcial(text)
            for uid in res.update_ids:
                new = rdoc.xpath("//*[@id=$i]", i=uid)
                if not new:
                    continue
                new = new[0]
                old = self.el(uid)
                if old is None:      # o A4J só avisa "Node for replace not found" e ignora
                    continue
                base = old.get("data-a4j-ctx")
                if base is None:
                    base = old.getparent().get("data-a4j-f", "")
                _anotar_forms(new, base)
                new.tail = old.tail
                old.getparent().replace(old, new)
                res.messages += _messages(new)
        if vs:
            for e in self.doc.xpath("//input[@name='javax.faces.ViewState']"):
                e.set("value", vs.group(1))
        return res

    # oncomplete ---------------------------------------------------------------
    def run_js(self, code: str):
        if not code.strip() or self._js_depth > 4:
            return
        self._js_depth += 1
        try:
            if re.search(r"\bif\b|\?|&&|\|\||\bswitch\b|\bfor\b|\bwhile\b", code):
                log_a4j(f"[a4j] oncomplete condicional não executado automaticamente: {code.strip()[:120]!r}")
                return
            for name, args in re.findall(r"([A-Za-z_]\w*)\s*\(([^)]*)\)", code):
                if args.strip() and name not in self.special_js and self.has_call(jsfunction=name):
                    log_a4j(f"[a4j] {name}({args.strip()[:40]}) tem argumentos; não executado automaticamente")
                    continue
                if name in self.special_js:
                    self.special_js[name](self)
                elif self.has_call(jsfunction=name):
                    self.call_jsfunction(name)
        finally:
            self._js_depth -= 1

    # mensagens da tela ----------------------------------------------------------
    def messages(self) -> list[str]:
        out = []
        for e in self.doc.xpath("//*[contains(@class,'rich-messages') or contains(@class,'rich-message')]"):
            out += _messages(e)
        return list(dict.fromkeys(out))


def _query_a4j(campos: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """A4J.Query.appendParameter: guarda os campos num objeto JS por nome. Nome repetido
    vira lista (valores juntos, na posição da 1ª ocorrência), mas se o valor guardado é
    falsy ("") ele é simplesmente sobrescrito."""
    q: dict[str, list[str]] = {}
    for k, v in campos:
        if k not in q or q[k] == [""]:
            q[k] = [v]
        else:
            q[k].append(v)
    return [(k, v) for k, vs in q.items() for v in vs]


_CAMPOS = ("input", "select", "textarea", "button")
_LIMITES_ESCOPO = {"td", "th", "table", "caption", "marquee", "object", "applet", "template", "html"}


def _anotar_forms(root, base: str = ""):
    """Anota em cada campo (data-a4j-dono) o form dono, como o parser HTML5 do navegador
    faz ao montar a página ou o fragmento de uma resposta A4J (outerHTML):
      - um <form> aberto com o 'form element pointer' preenchido é ignorado;
      - o </form> seguinte zera o ponteiro e tira o form aberto da pilha: o que vier
        depois que os elementos abertos dentro dele fecharem fica FORA dele;
      - campo criado com ponteiro preenchido pertence a esse form; senão, ao form
        ancestral (no fragmento, o ancestral é o do ponto de inserção: ``base``).
    Em cada elemento, data-a4j-f guarda o form em que os filhos dele caem."""
    pilha: list[list] = []          # [elemento, form dos filhos]
    ponteiro = base or None         # str = form do contexto (fora da pilha); elemento = form real
    for ev, el in etree.iterwalk(root, events=("start", "end")):
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname.lower()
        if ev == "start":
            pai = pilha[-1][1] if pilha else base
            f = pai
            if tag == "form":
                if ponteiro is None:
                    ponteiro, f = el, el.get("id") or ""
                else:
                    el.set("data-a4j-ignorado", "1")
            elif tag in _CAMPOS:
                dono = ponteiro.get("id") if isinstance(ponteiro, etree._Element) else pai
                el.set("data-a4j-dono", dono or "")
            el.set("data-a4j-f", f or "")
            el.set("data-a4j-ctx", pai or "")   # form em que o PRÓPRIO elemento caiu
            pilha.append([el, f])
            continue
        if tag == "form" and ponteiro is not None and el is not ponteiro:
            if isinstance(ponteiro, etree._Element):
                k = next((k for k, x in enumerate(pilha) if x[0] is ponteiro), None)
                if k is not None and not any(etree.QName(x[0]).localname.lower() in _LIMITES_ESCOPO
                                             for x in pilha[k + 1:]):
                    pilha[k][1] = pilha[k - 1][1] if k > 0 else base
            ponteiro = None
        elif el is ponteiro:
            ponteiro = None
        pilha.pop()


def _opt_value(o) -> str:
    v = o.get("value")
    return v if v is not None else text_of(o)       # sem value: o navegador manda o texto


def _sel_value(e):
    sel = [o for o in e.iter("option") if "selected" in o.attrib]
    if sel:
        return _opt_value(sel[-1])                    # vários 'selected': vale o último
    first = next(e.iter("option"), None)
    return _opt_value(first) if first is not None else ""


def _messages(el) -> list[str]:
    out = []
    for m in el.xpath(".//*[contains(@class,'rich-messages-label') or contains(@class,'rich-message-label')"
                      " or contains(@class,'alert')]") + \
            ([el] if "rich-messages" in (el.get("class") or "") else []):
        t = text_of(m)
        if t:
            out.append(t)
    return list(dict.fromkeys(out))


_XML_PARSER = etree.XMLParser(recover=False, resolve_entities=False, huge_tree=True)
_XML_PARSER.set_element_class_lookup(LH.HtmlElementClassLookup())


def _parse_parcial(text: str):
    """O A4J lê a resposta parcial como XML (Sarissa): o aninhamento de forms é o do
    markup, diferente do parser HTML. Reproduz isso; cai para HTML se o XML falhar."""
    t = _strip_xml_decl(text)
    t = re.sub(r'\sxmlns="[^"]*"', "", t, count=1)
    t = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)(\w+);",
               lambda m: htmlmod.unescape(m.group(0)), t)
    try:
        doc = etree.fromstring(t.encode("utf-8"), _XML_PARSER)
    except etree.XMLSyntaxError as e:     # o navegador (Sarissa) também não aplicaria nada
        raise A4JError(f"resposta A4J malformada; nada aplicado ({e})")
    if doc is None:
        raise A4JError("resposta A4J vazia ou malformada; nada aplicado")
    return doc


def _strip_xml_decl(text: str) -> str:
    return re.sub(r"^\s*<\?xml[^>]*\?>", "", text or "<html/>")


def _js_fechar_vinculacao_parte(p: Page):
    """fecharVinculacaoParteProcesso(): a variável `polo` é renderizada no HTML."""
    m = re.search(r'function fecharVinculacaoParteProcesso\(\)\s*\{.*?var polo\s*=\s*"([^"]*)"',
                  p.text(), re.S)
    polo = m.group(1) if m else ""
    if polo == "A":
        p.call_jsfunction("reRenderPoloAtivo", optional=True)
    elif polo == "P":
        p.call_jsfunction("reRenderPoloPassivo", optional=True)
    else:
        p.call_jsfunction("reRenderOutrosParticipantes", optional=True)
        p.call_jsfunction("resetarParticipantes", optional=True)


def rows_with_text(page: Page, xpath_rows: str, *texts: str) -> Iterable:
    """Linhas (tr) cujo texto contém todos os ``texts`` (comparação normalizada)."""
    want = [norm(t) for t in texts]
    for tr in page.els(xpath_rows):
        t = norm(text_of(tr))
        if all(w in t for w in want):
            yield tr
