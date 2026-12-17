"""Teste offline: roda o roteiro contra as respostas gravadas no HAR, sem rede.

Um transporte falso devolve, para cada requisição do script, a resposta que o PJe deu
ao navegador na captura real, e compara campo a campo o que o script enviou com o que
o navegador enviou. Nada sai da máquina; nenhum dado do HAR é gravado em disco
(os PDFs de teste são arquivos fictícios em pasta temporária, com os mesmos nomes/tamanhos).

  python teste_replay_har.py ../pje1g-trf5-protocolo-pet-inicial/protocolando-peticao-inicial-pje1g-trf5.har

Com --assuntos, testa só a etapa dos assuntos, contra a 2ª captura (dois assuntos, sem protocolo):

  python teste_replay_har.py --assuntos ../pje1g-trf5-protocolo-pet-inicial/com-crianca-representada/protocolo-bpc-concessao-crianca-representada-mpf.har
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, unquote_plus, urlparse

import protocolar_inicial as PI

IGNORAR = {"javax.faces.ViewState", "AJAX:EVENTS_COUNT", ""}


class Resp:
    def __init__(self, e, url=None):
        c = e["response"]["content"]
        self.status_code = e["response"]["status"]
        self.text = c.get("text") or ""
        self.headers = {h["name"]: h["value"] for h in e["response"]["headers"]}
        self.headers["Location"] = self.headers.get("location", self.headers.get("Location", ""))
        self.url = url or e["request"]["url"]

    def json(self):
        return json.loads(self.text)


class FakeOk:
    status_code = 200
    text = "ok"
    headers = {}
    url = ""


def har_params(e) -> list[tuple[str, str]]:
    pd = e["request"].get("postData") or {}
    if pd.get("params"):
        if "multipart" in (pd.get("mimeType") or ""):
            return [(p["name"], p.get("value", "") or "") for p in pd["params"]]
        return [(unquote_plus(p["name"]), unquote_plus(p.get("value", "") or "")) for p in pd["params"]]
    if pd.get("text") and "urlencoded" in (pd.get("mimeType") or ""):
        return parse_qsl(pd["text"], keep_blank_values=True)
    return []


def gatilhos(params) -> set[str]:
    return {k for k, v in params if k == v and k not in ("AJAXREQUEST", "ajaxSingle")}


class HarReplay:
    def __init__(self, entries):
        self.E = [(i, e) for i, e in enumerate(entries)
                  if "pje1g.trf5.jus.br/pje/" in e["request"]["url"]
                  and ("/seam/resource/upload" in e["request"]["url"] or ".seam" in e["request"]["url"])
                  and e["request"]["method"] in ("GET", "POST")]
        self.pos = 0
        self.usados = set()
        self.diffs = 0
        self.pulados = []
        self.casados = 0

    def _achar(self, pred):
        """Próxima entrada não usada que casa (tolera reordenação assíncrona do navegador)."""
        for k in range(self.pos, len(self.E)):
            if k in self.usados:
                continue
            i, e = self.E[k]
            if pred(e):
                self.usados.add(k)
                while self.pos in self.usados:
                    self.pos += 1
                return i, e
        raise AssertionError(f"nenhuma entrada do HAR corresponde à requisição do script (a partir de #{self.E[self.pos][0]})")

    def get(self, url, allow_redirects=True, **kw):
        path = urlparse(url).path
        i, e = self._achar(lambda e: e["request"]["method"] == "GET" and urlparse(e["request"]["url"]).path == path)
        self.casados += 1
        print(f"  GET  #{i:<3} {path}")
        return Resp(e)

    def post(self, url, data=None, files=None, headers=None, allow_redirects=False, json=None, **kw):
        u = urlparse(url)
        if "arquivoAssinadoUpload" in u.path:
            print(f"  POST (fora do HAR) {u.path} campos={sorted((data or {}).keys())}")
            return FakeOk()
        data = list(data.items()) if isinstance(data, dict) else list(data or [])
        if files:
            i, e = self._achar(lambda e: e["request"]["method"] == "POST"
                               and urlparse(e["request"]["url"]).path == u.path
                               and ("_richfaces_upload_uid" in u.query) == ("_richfaces_upload_uid" in e["request"]["url"]))
            self.casados += 1
            print(f"  POST #{i:<3} {u.path} (multipart, {files[0][1][0]})")
            hp = har_params(e)
            if hp:
                self.comparar(i, data + [(files[0][0], "(binário)")],
                              [(k, v) for k, v in hp if k != "null"], multipart=True)
            return Resp(e)
        g = gatilhos(data)
        self.ultimo = (g, data)
        i, e = self._achar(lambda e: e["request"]["method"] == "POST" and urlparse(e["request"]["url"]).path == u.path
                           and g and g <= gatilhos(har_params(e)))
        self.casados += 1
        print(f"  POST #{i:<3} {sorted(g)[-1][:80]}")
        self.comparar(i, data, har_params(e))
        return Resp(e)

    def comparar(self, i, nossos, deles, multipart=False):
        a = [(k, v) for k, v in nossos if k not in IGNORAR]
        b = [(k, v) for k, v in deles if k not in IGNORAR]
        if multipart:
            b = [(k, "(binário)" if k == "file[]" else v) for k, v in b]
        sa, sb = sorted(a), sorted(b)
        if sa != sb:
            self.diffs += 1
            da, db = dict(a), dict(b)
            print(f"     ≠ DIFERENÇA na entrada #{i}:")
            for k in sorted(set(da) | set(db)):
                if da.get(k) != db.get(k):
                    print(f"       {k[:80]}: script={str(da.get(k))[:70]!r}  navegador={str(db.get(k))[:70]!r}")
            ca, cb = [k for k, _ in a], [k for k, _ in b]
            for k in set(ca) | set(cb):
                if ca.count(k) != cb.count(k):
                    print(f"       {k[:80]}: repetições script={ca.count(k)} navegador={cb.count(k)}")


def caso_do_har(E, pasta: Path) -> dict:
    """Monta o caso de teste a partir do próprio HAR (sem gravar dados reais em disco)."""
    def params(i):
        return dict(har_params(E[i]))
    cpf = params(100)["preCadastroPessoaFisicaForm:preCadastroPessoaFisica_nrCPFDecoration:preCadastroPessoaFisica_nrCPF"]
    principal = [v for k, v in har_params(E[160])
                 if k == "uploadDocumentoPrincipalDecoration:uploadDocumentoPrincipal:file" and v][0].split("\\")[-1]
    arr = json.loads(json.loads(params(191)["jsonProcessoDocumento"])["array"])
    tipos = {"380": "Instrumento de Procuração", "362": "Documento de Identificação", "360": "Documento Comprobatório"}
    ult = dict(har_params(E[277]))
    anexos = []
    for k, a in enumerate(arr):
        f = pasta / a["nome"]
        marca = f"%PDF-1.4\n% {a['nome']}\n".encode()      # conteúdo único por arquivo
        f.write_bytes(marca + b"0" * max(0, a["tamanho"] - len(marca)))
        anexos.append({"arquivo": str(f), "tipo": tipos[ult[f"j_id1073:{k}:tipoDoc"]],
                       "descricao": ult[f"j_id1073:{k}:descDoc"]})
    (pasta / principal).write_bytes(b"%PDF-1.4\n" + b"0" * 1000)
    c = params(154)
    return {
        "area_direito": "DIREITO PREVIDENCIÁRIO", "jurisdicao": "CE / Fortaleza",
        "classe": "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)",
        "assunto": {"busca": "BENEFICIO ASSISTENCIAL", "codigo": 11946},
        "polo_ativo": [{"cpf": cpf, "tipo_parte": "AUTOR"}],
        "polo_passivo": [{"orgao": "INSTITUTO NACIONAL DO SEGURO SOCIAL - INSS",
                          "cnpj": "29.979.036/0001-40", "busca": "INSS"}],
        "outros_participantes": [{"orgao": "CEAB-DJ INSS", "cnpj": "29.979.036/0014-65",
                                  "busca": "INSS", "participacao": "ÓRGÃO DE CUMPRIMENTO"}],
        "justica_gratuita": True, "tutela_liminar": False,
        "valor_causa": c["formAdicionarCaracteristicasProcesso:valorCausa:valorCausaDecoration:valorCausa"],
        "prioridades": ["Pessoa com deficiência"],
        "peticao_inicial": {"arquivo": str(pasta / principal), "tipo": "Petição Inicial",
                            "descricao": params(158)["ipDescDecoration:ipDesc"]},
        "anexos": anexos,
    }


def main(har: str):
    E = json.load(open(har, encoding="utf-8"))["log"]["entries"]
    with tempfile.TemporaryDirectory() as tmp:
        caso_json = Path(tmp) / "caso.json"
        caso_json.write_text(json.dumps(caso_do_har(E, Path(tmp)), ensure_ascii=False), encoding="utf-8")
        caso = PI.carregar_caso(caso_json)
        rp = HarReplay(E)
        pet = PI.Peticionador(rp, caso)
        etapas = [pet.dados_iniciais, pet.assunto, pet.partes, pet.caracteristicas, pet.documentos]
        for et in etapas:
            et()
        # os PDFs do teste são falsos: usa o md5 que o PJe calculou na gravação, na mesma ordem
        lista_har = re.search(r'getUrlAssinaturas\(\)\s*\{\s*return\s*"([^"]*)"',
                              E[280]["response"]["content"].get("text", "")).group(1)
        md5_har = re.findall(r"md5=([0-9a-f]{32})", lista_har)
        docs = [caso["peticao_inicial"], *caso["anexos"]]
        mapa = {str(d["arquivo"]): h for d, h in zip(docs, md5_har)}
        PI.md5 = lambda path: mapa[str(path)]
        try:
            import certificado
            certificado.assinar = lambda modo, itens, thumb=None: certificado.Assinatura(
                ["c2ln"] * len(itens), [b"\x30\x03\x02\x01\x00"], "TESTE", "-")
            pet.assinar()
            print("  protocolo:", pet.protocolar())
        except Exception as e:  # noqa: BLE001
            print("  (assinatura/protocolo):", type(e).__name__, e)
            raise
    print(f"\nRequisições casadas com o HAR: {rp.casados} | diferenças de campos: {rp.diffs}")
    pul = [i for k, (i, _) in enumerate(rp.E) if k not in rp.usados]
    print(f"Entradas do HAR que o script não reproduziu: {pul}")
    return 0 if rp.diffs == 0 else 2


def main_assuntos(har: str) -> int:
    E = json.load(open(har, encoding="utf-8"))["log"]["entries"]
    caso = {"assuntos": [{"busca": "BENEFICIO ASSISTENCIAL", "codigo": 11946},
                         {"busca": "CONCESSÃO", "codigo": 6177}]}
    rp = HarReplay(E)
    pet = PI.Peticionador(rp, caso)
    pet.p.load(PI.PJE + "/Processo/update.seam?idProcesso=0")
    pet.assunto()
    falhas = 0
    for nome, lista in (("principal trocado", [6177, 11946]), ("assunto a menos", [11946]),
                        ("assunto errado", [11946, 6178])):
        pet.caso = {"assuntos": [{"busca": "x", "codigo": c} for c in lista]}
        try:
            pet.conferir_assuntos()
            falhas += 1
            print(f"  ERRO: a conferência aceitou '{nome}'")
        except PI.Falha as e:
            print(f"  recusado ({nome}): {e}")
    print(f"\nRequisições casadas com o HAR: {rp.casados} | diferenças de campos: {rp.diffs}")
    return 0 if rp.diffs == 0 and not falhas else 2


if __name__ == "__main__":
    if sys.argv[1] == "--assuntos":
        sys.exit(main_assuntos(sys.argv[2]))
    sys.exit(main(sys.argv[1]))
