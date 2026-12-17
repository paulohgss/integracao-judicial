"""Protocolo de petição inicial no PJe TRF5 1º grau, pelo terminal, sem navegador.

Uso:
  python protocolar_inicial.py casos/<caso>.json --ensaio     # monta o rascunho e PARA
  python protocolar_inicial.py casos/<caso>.json --continuar <idProcesso>  # retoma um rascunho
  python protocolar_inicial.py casos/<caso>.json              # monta, mostra o resumo e,
                                                              # só se você digitar PROTOCOLAR,
                                                              # assina e protocola

O roteiro espelha, passo a passo, o protocolo real capturado em
../pje1g-trf5-protocolo-pet-inicial/*.har (ver README.md desta pasta).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

from lxml import html as LH

from a4j import NOSEL, A4JError, Page, norm, rows_with_text, text_of

BASE = "https://pje1g.trf5.jus.br"
PJE = BASE + "/pje"


class Falha(RuntimeError):
    pass


def texto_visivel(el) -> str:
    partes = []
    for t in el.xpath(".//text()[not(ancestor::script) and not(ancestor::style)]"):
        partes.append(t)
    return re.sub(r"\s+", " ", " ".join(partes)).strip()


def log(msg: str):
    print(msg, flush=True)


# ── caso ───────────────────────────────────────────────────────────────────────

_OBRIGATORIOS = {"area_direito": str, "jurisdicao": str, "classe": str,
                 "polo_ativo": list, "polo_passivo": list, "justica_gratuita": bool,
                 "tutela_liminar": bool, "valor_causa": str, "peticao_inicial": dict, "anexos": list}
# Chaves aceitas (MODELO-DO-CASO.md). Qualquer outra é recusada: um campo que o script não
# executa (ex. `representante`, `segredo_justica`) não pode ser ignorado em silêncio.
_CHAVES = {
    "caso": set(_OBRIGATORIOS) | {"pasta", "titulo", "cpf_advogado", "outros_participantes",
                                  "prioridades", "assunto", "assuntos"},
    "assunto": {"busca", "codigo"},
    "polo_ativo": {"cpf", "tipo_parte", "nome"},
    "polo_passivo": {"orgao", "cnpj", "busca"},
    "outros_participantes": {"orgao", "cnpj", "busca", "participacao"},
    "peticao_inicial": {"arquivo", "tipo", "descricao"},
    "anexos": {"arquivo", "tipo", "descricao"},
}


def _chaves_desconhecidas(caso: dict) -> list[str]:
    def sobra(onde: str, obj, aceitas: set) -> list[str]:
        if not isinstance(obj, dict):
            return [f"{onde} deveria ser um objeto"]
        return [f"{onde}: '{k}' não é campo do modelo (ou ainda não é executado pelo script)"
                for k in obj if not k.startswith("_") and k not in aceitas]
    erros = sobra("caso", caso, _CHAVES["caso"])
    if "assunto" in caso:
        erros += sobra("assunto", caso["assunto"], _CHAVES["assunto"])
    if isinstance(caso.get("assuntos"), list):
        for i, item in enumerate(caso["assuntos"]):
            erros += sobra(f"assuntos[{i}]", item, _CHAVES["assunto"])
    if isinstance(caso.get("peticao_inicial"), dict):
        erros += sobra("peticao_inicial", caso["peticao_inicial"], _CHAVES["peticao_inicial"])
    for grupo in ("polo_ativo", "polo_passivo", "outros_participantes", "anexos"):
        if isinstance(caso.get(grupo), list):
            for i, item in enumerate(caso[grupo]):
                erros += sobra(f"{grupo}[{i}]", item, _CHAVES[grupo])
    return erros


def assuntos_do_caso(caso: dict) -> list[dict]:
    """Os assuntos, o principal primeiro: `assuntos` (lista) ou `assunto` (um só)."""
    return caso["assuntos"] if "assuntos" in caso else [caso["assunto"]]


def validar_caso(caso: dict) -> None:
    """Confere o modelo (MODELO-DO-CASO.md) ANTES de acessar o PJe: um campo faltando no meio
    do roteiro deixaria um rascunho pela metade."""
    erros = _chaves_desconhecidas(caso)
    for k, tipo in _OBRIGATORIOS.items():
        if k not in caso:
            erros.append(f"falta '{k}'")
        elif not isinstance(caso[k], tipo):
            erros.append(f"'{k}' deveria ser {tipo.__name__}")
    if ("assunto" in caso) == ("assuntos" in caso):
        erros.append("informe 'assunto' ou 'assuntos' (um dos dois)")
    elif "assuntos" in caso and (not isinstance(caso["assuntos"], list) or not caso["assuntos"]):
        erros.append("'assuntos' deveria ser uma lista com ao menos um assunto")
    if erros:
        raise Falha("caso inválido: " + "; ".join(erros))
    assuntos = assuntos_do_caso(caso)
    if any(not a.get("busca") or not re.fullmatch(r"\d+", str(a.get("codigo", ""))) for a in assuntos):
        erros.append("cada assunto precisa de 'busca' e 'codigo' (número)")
    if len({str(a.get("codigo")) for a in assuntos}) != len(assuntos):
        erros.append("há assunto repetido")
    if not caso["polo_ativo"] or not caso["polo_passivo"]:
        erros.append("polo_ativo e polo_passivo não podem ser vazios")
    for i, pt in enumerate(caso["polo_ativo"]):
        if len(re.sub(r"\D", "", str(pt.get("cpf", "")))) != 11:
            erros.append(f"polo_ativo[{i}]: 'cpf' com 11 dígitos")
    for grupo in ("polo_passivo", "outros_participantes"):
        for i, pt in enumerate(caso.get(grupo, [])):
            for k in ("orgao", "cnpj") + (("participacao",) if grupo == "outros_participantes" else ()):
                if not pt.get(k):
                    erros.append(f"{grupo}[{i}]: falta '{k}'")
    if not re.fullmatch(r"\d{1,3}(\.\d{3})*,\d{2}", caso["valor_causa"]):
        erros.append("valor_causa no formato brasileiro, ex. \"47.301,80\"")
    if not isinstance(caso.get("prioridades", []), list):
        erros.append("'prioridades' deveria ser lista")
    if not caso["peticao_inicial"].get("arquivo"):
        erros.append("peticao_inicial precisa de 'arquivo'")
    for i, d in enumerate(caso["anexos"]):
        if not d.get("arquivo") or not d.get("tipo"):
            erros.append(f"anexos[{i}]: precisa de 'arquivo' e 'tipo'")
    if erros:
        raise Falha("caso inválido: " + "; ".join(erros))


def carregar_caso(path: Path) -> dict:
    caso = json.loads(path.read_text(encoding="utf-8"))
    validar_caso(caso)
    pasta = Path(caso.get("pasta", path.parent))
    for d in [caso["peticao_inicial"], *caso["anexos"]]:
        f = Path(d["arquivo"])
        d["arquivo"] = f if f.is_absolute() else pasta / f
        if not d["arquivo"].is_file():
            raise Falha(f"arquivo não encontrado: {d['arquivo']}")
        if d["arquivo"].suffix.lower() != ".pdf":
            raise Falha(f"só PDF é aceito pelo roteiro: {d['arquivo'].name}")
        if d["arquivo"].stat().st_size > 10 * 1024 * 1024:
            raise Falha(f"PDF acima de 10 MB (limite do PJe): {d['arquivo'].name}")
        d.setdefault("descricao", d["arquivo"].stem)
    nomes = [d["arquivo"].name for d in caso["anexos"]]
    if len(set(nomes)) != len(nomes):
        raise Falha("há anexos com o mesmo nome de arquivo (o PJe recusa)")
    vistos: dict[str, str] = {}
    for d in [caso["peticao_inicial"], *caso["anexos"]]:
        h = md5(d["arquivo"])
        if h in vistos:   # a conferência por MD5 não distinguiria os dois
            raise Falha(f"'{d['arquivo'].name}' tem o mesmo conteúdo de '{vistos[h]}'")
        vistos[h] = d["arquivo"].name
    return caso


def confirmar(pergunta: str, detalhes: str = "", id_processo: str = "") -> str:
    """Pede a confirmação numa janela com o resumo (ou no terminal, com --sem-janela).
    Com PJE_CONFIRMA_ARQUIVO, espera nesse arquivo o texto `PROTOCOLAR <idProcesso>` gravado
    DEPOIS desta pergunta (arquivo antigo é apagado; até 10 min; sem resposta = não protocola)."""
    import os
    import janela
    arq = os.environ.get("PJE_CONFIRMA_ARQUIVO")
    if not arq:
        if janela.disponivel():
            log("\n[confirmação] veja a janela: digite PROTOCOLAR para assinar e protocolar.")
            try:
                return janela.confirmar_protocolo(detalhes)
            except Exception as e:      # janela falhou: segue pelo terminal (com o resumo no log)
                log(f"(a janela de confirmação não abriu: {e})")
        return input(pergunta)
    import entrada
    esperado = f"PROTOCOLAR {id_processo}".strip()
    log(pergunta.strip() + f"\n[AGUARDANDO CONFIRMAÇÃO no arquivo {arq}: grave '{esperado}']")
    r = entrada.esperar_arquivo(arq, lambda t: True, log=log)
    if r is None:
        return ""
    return "PROTOCOLAR" if r.split() == esperado.split() else ""


_ROTULOS_RESUMO = ["Dados do processo", "Jurisdição", "Classe", "Valor da causa", "Detalhes do processo",
                   "Assuntos", "Polo ativo", "Polo passivo", "Outros interessados", "Segredo de justiça?",
                   "Justiça gratuita?", "Pedido de liminar"]


def formatar_resumo(t: str) -> str:
    """Quebra o texto corrido da aba Protocolar em linhas, pelos rótulos conhecidos."""
    for r in _ROTULOS_RESUMO:
        t = t.replace(" " + r, "\n" + r)
    t = re.sub(r"\s+(Número do processo Órgão julgador Data da distribuição)", "", t)
    t = re.sub(r"\)\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ ]{3,}\s-)", ")\n    ", t)
    return t.strip()


def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


# ── roteiro ────────────────────────────────────────────────────────────────────

class Peticionador:
    def __init__(self, http, caso: dict):
        self.http = http
        self.caso = caso
        self.p = Page(http, log=log)
        self.id_processo: str | None = None
        self.assinaturas_enviadas = 0       # para descrever falhas no meio da assinatura
        self.protocolo_enviado = False      # o botão Protocolar já foi enviado?

    # utilidades -----------------------------------------------------------
    def checar_mensagens(self, res, etapa: str, fatal_se=None):
        msgs = [m for m in res.messages if m]
        for m in msgs:
            log(f"    [PJe] {m}")
        if fatal_se and any(re.search(fatal_se, norm(m)) for m in msgs):
            raise Falha(f"{etapa}: o PJe recusou — {' | '.join(msgs)}")

    def tab(self, tab_id: str):
        self.p.fire(trigger=tab_id, label=f"aba {tab_id}")

    # 1. dados iniciais ----------------------------------------------------
    def dados_iniciais(self):
        c = self.caso
        log("[1] Dados iniciais")
        p = self.p
        p.load(PJE + "/Processo/cadastrar.seam?newInstance=true")
        for campo, rotulo in (("areaDireitoCombo", c["area_direito"]),
                              ("jurisdicaoCombo", c["jurisdicao"]),
                              ("classeJudicialCombo", c["classe"])):
            cid = p.find_id(campo)
            v = p.select_label(cid, rotulo)
            log(f"    {campo}: {rotulo} (value {v})")
            p.fire(owner=cid, event="onchange", label=campo)
        res = p.fire(trigger="processoTrfForm:incluiProcessoButton", label="incluir")
        m = re.search(r"idProcesso=(\d+)", p.url or "")
        if not res.redirect or not m:
            self.checar_mensagens(res, "dados iniciais")
            raise Falha("o PJe não criou o rascunho do processo (veja as mensagens acima)")
        self.id_processo = m.group(1)
        log(f"    rascunho criado: idProcesso={self.id_processo}")

    def abrir_rascunho(self, id_processo: str):
        """Abre um rascunho existente, como o link de 'Processos não protocolados'."""
        log(f"[1] Abrindo o rascunho idProcesso={id_processo}")
        p = self.p
        p.load(f"{PJE}/Processo/update.seam?idProcesso={id_processo}&documentoReclamante="
               "&tab=assunto&cadastraProcessoConsumidorGovBr=false")
        if not p.has_call(trigger="novoAnexo") or not p.has_call(trigger="informativo"):
            raise Falha(f"o PJe não abriu o rascunho {id_processo} para edição (parei em {p.url})")
        self.id_processo = id_processo

    def preparar_assinatura(self):
        """Aba de documentos pronta para assinar: principal em PDF, lista conferida com a pasta.
        ATENÇÃO: ao (re)abrir a aba o PJe pode marcar 'Editor' (HTML); qualquer envio do
        formulário nesse estado troca a petição PDF por um texto vazio do editor. Por isso
        o 1º envio, se preciso, é só a troca do rádio para PDF."""
        log("\n[6] Documentos para assinatura")
        p = self.p
        self.tab("novoAnexo")
        self.salvar_pagina("aba-documentos")
        self.garantir_pdf()
        self.listar_documentos()
        if md5(self.caso["peticao_inicial"]["arquivo"]) not in {i["hash"] for i in self.lista_assinaturas()}:
            log("    a petição principal no PJe difere do PDF do caso: reenviando o PDF")
            self.enviar_principal()
            self.listar_documentos()
        return self.conferir_integridade()

    def garantir_pdf(self):
        p = self.p
        tipo = p.value("raTipoDocPrincipal")
        if tipo == "PDF":
            return
        log(f"    a aba veio com a principal em modo {tipo}: marcando PDF (sem enviar mais nada)")
        radio = p.els("//input[@name='raTipoDocPrincipal' and @value='PDF']")
        if not radio:
            raise Falha("não achei a opção PDF da petição principal")
        p.set("raTipoDocPrincipal", "PDF")
        p.fire(owner=radio[0].get("id"), event="onchange", auto_js=False, label="principal = PDF")
        if p.value("raTipoDocPrincipal") != "PDF":
            raise Falha("o PJe não aceitou a troca da principal para PDF")

    def listar_documentos(self):
        """A lista id/md5 dos documentos vem com o 1º passo do botão 'Assinar documento(s)'
        (prepararParaAssinar), que não assina nada. Só é acionado com a principal em PDF."""
        p = self.p
        if p.value("raTipoDocPrincipal") != "PDF":
            raise Falha("a petição principal não está no modo PDF; não aciono a assinatura")
        log("    pedindo ao PJe a lista de documentos (prepararParaAssinar; não assina nada)")
        res = p.call_jsfunction("prepararParaAssinar", auto_js=False)
        if (res.data or "").strip("' ") != "sucesso":
            self.checar_mensagens(res, "listar documentos")
            raise Falha(f"o PJe não devolveu a lista de documentos (data={res.data!r})")
        if not self.lista_assinaturas():
            raise Falha("o PJe não listou documentos para assinar (já assinados? rascunho vazio?); "
                        "confira o rascunho no navegador")

    def salvar_pagina(self, nome: str):
        import os
        d = os.environ.get("PJE_DEBUG_DIR")
        if d:
            from lxml import html as LH
            Path(d, f"{nome}.html").write_bytes(LH.tostring(self.p.doc, encoding="utf-8"))

    # 2. assunto -------------------------------------------------------------
    def assunto(self):
        """Inclui os assuntos na ordem do caso. No PJe, o primeiro incluído vira o principal;
        a conferência no fim não confia nisso e lê a marca da grade."""
        for a in assuntos_do_caso(self.caso):
            self.incluir_assunto(a)
        self.conferir_assuntos()

    def incluir_assunto(self, a: dict):
        log(f"[2] Assunto: {a['codigo']} ({a['busca']})")
        p = self.p
        campo = p.find_id("assuntoCompleto")
        p.set(campo, a["busca"])
        p.fire(trigger="r_processoAssuntoListSearchForm:search", label="buscar assunto")
        alvo = None
        for tr in p.els("//*[@id='r_processoAssuntoListList']//tr[contains(@class,'rich-table-row')]"):
            if any(text_of(td) == str(a["codigo"]) for td in tr.xpath("./td")):
                alvo = tr
                break
        if alvo is None:
            raise Falha(f"assunto {a['codigo']} não apareceu na primeira página da busca "
                        f"'{a['busca']}': use uma busca mais específica")
        link = alvo.xpath(".//a[@onclick]")[0].get("id")
        res = p.fire(owner=link, event="onclick", label="selecionar assunto")
        self.checar_mensagens(res, "assunto", fatal_se=r"erro|nao foi possivel")

    def assuntos_associados(self) -> list[tuple[str, bool]]:
        """A grade "Assuntos Associados": [(código, é o principal?)]."""
        saida = []
        for tr in self.p.els("//*[@id='l_processoAssuntoListList']//tr[contains(@class,'rich-table-row')]"):
            codigos = [t for t in (text_of(td) for td in tr.xpath("./td")) if re.fullmatch(r"\d+", t)]
            if len(codigos) != 1:
                raise Falha(f"não entendi uma linha da grade de assuntos do PJe: {codigos}")
            # a marca é uma imagem: radio-button_16x16.png (sim) ou radio-button-uncheck_16x16.png (não)
            marcado = bool(tr.xpath(".//img[contains(@src,'/radio-button_')]"))
            saida.append((codigos[0], marcado))
        return saida

    def conferir_assuntos(self):
        esperados = [str(a["codigo"]) for a in assuntos_do_caso(self.caso)]
        grade = self.assuntos_associados()
        if sorted(c for c, _ in grade) != sorted(esperados):
            raise Falha(f"os assuntos no PJe ({[c for c, _ in grade]}) não são os do caso ({esperados})")
        principais = [c for c, marcado in grade if marcado]
        if principais != [esperados[0]]:
            raise Falha(f"o assunto principal no PJe é {principais}, e o do caso é {esperados[0]}")
        log(f"    assuntos conferidos: principal {esperados[0]}"
            + (f"; secundários {', '.join(esperados[1:])}" if esperados[1:] else ""))

    # 3. partes -----------------------------------------------------------------
    def partes(self):
        log("[3] Partes")
        self.tab("tabPartes")
        for parte in self.caso["polo_ativo"]:
            self.incluir_pessoa_fisica(parte, "formVincularPoloAtivo")
        for parte in self.caso["polo_passivo"]:
            self.incluir_orgao(parte, "formVincularPoloPassivo", "preCadastroPessoaFisicaForm")
        for parte in self.caso.get("outros_participantes", []):
            self.incluir_participante(parte)

    def abrir_vinculacao(self, form_vincular: str):
        self.p.fire(pred=lambda c: c.form_id == form_vincular and ":sup" in c.trigger
                    and "Rep" not in c.trigger.split(":")[-1], label=f"abrir {form_vincular}")

    def escolher_tipo_da_parte(self, rotulo: str):
        """1º passo do modal, "Tipo da Parte". No JEF a lista só tem um tipo e já vem marcada, com o
        pré-cadastro na tela. No Procedimento Comum vem em "Selecione" e o pré-cadastro só
        aparece depois da escolha."""
        p = self.p
        combos = [e.get("name") for e in p.els("//*[@id='mpAssociarParteProcesso']//form//select[@onchange]")
                  if any(c.params.get("ajaxSingle") == e.get("name") for c in p.calls())
                  and e.xpath("ancestor::form[not(contains(@id,'CadastroPessoa'))]")]
        if len(combos) != 1:
            raise Falha(f"não entendi a tela de inclusão da parte ({len(combos)} listas no 1º passo)")
        combo = combos[0]
        atual = next((t for v, t in p.options(combo) if v == p.value(combo)), "")
        if norm(atual) != norm(rotulo):
            p.select_label(combo, rotulo)
            log(f"      tipo da parte: {rotulo}")
            p.fire(pred=lambda c: c.params.get("ajaxSingle") == combo, label="tipo da parte")
        if not p.by_name("preCadastroPessoaFisicaForm:tipoPessoaDecoration:tipoPessoa"):
            raise Falha(f"o PJe não abriu o pré-cadastro da parte depois de escolher '{rotulo}'")

    def incluir_pessoa_fisica(self, parte: dict, form_vincular: str):
        p = self.p
        cpf = re.sub(r"\D", "", parte["cpf"])
        cpf_fmt = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
        log(f"    polo ativo: CPF {cpf_fmt} como {parte.get('tipo_parte', 'AUTOR')}")
        self.abrir_vinculacao(form_vincular)
        self.escolher_tipo_da_parte(parte.get("tipo_parte", "AUTOR"))
        f = "preCadastroPessoaFisicaForm"
        p.set_and_fire(f"{f}:tipoPessoaDecoration:tipoPessoa", "F",
                       f"{f}:tipoPessoaDecoration:supTipoPessoa", label="tipo pessoa F")
        p.set(p.find_id("_nrCPF"), cpf_fmt)
        res = p.fire(trigger=f"{f}:pesquisarDocumentoPrincipal", label="pesquisar CPF")
        self.checar_mensagens(res, "pesquisa do CPF", fatal_se=r"invalido|nao encontrad|erro")
        nome = p.value(f"{f}:dsNomeCivil") or ""
        if not nome:
            raise Falha(f"o PJe/Receita não devolveu nome para o CPF {cpf_fmt}")
        log(f"      nome civil: {nome}")
        if parte.get("nome") and norm(parte["nome"]) != norm(nome):
            raise Falha(f"nome do CPF ({nome}) difere do esperado ({parte['nome']})")
        p.fire(trigger=f"{f}:btnConfirmarCadastro", label="confirmar cadastro")
        g = "formInserirParteProcesso"
        p.select_label(f"{g}:tpParteAlteracao", parte.get("tipo_parte", "AUTOR"))
        res = p.fire(trigger=f"{g}:btnInserirParteProcesso", label="inserir parte")
        self.checar_mensagens(res, "inserir parte",
                              fatal_se=r"obrigatori|invalido|erro|nao foi possivel")
        if cpf_fmt not in p.text():
            raise Falha("a parte não apareceu no polo ativo depois de inserida")

    def buscar_orgao(self, f: str, parte: dict):
        """Pesquisa o órgão público e seleciona a linha pelo CNPJ (pagina se preciso)."""
        p = self.p
        p.set_and_fire(f"{f}:tipoPessoaDecoration:tipoPessoa", "J",
                       f"{f}:tipoPessoaDecoration:supTipoPessoa", label="tipo pessoa J")
        radio = f"{f}:isOrgaoPublico1Decoration:isOrgaoPublico1SelectOneRadio"
        if p.by_name(radio) and p.value(radio) != "true":
            p.set(radio, "true")
            sup = [c for c in p.calls() if c.params.get("ajaxSingle") == radio]
            if sup:
                p.submit(sup[-1], label="órgão público")
        nome_campo = [e.get("name") for e in p.els(f"//input[contains(@name,'_nomePJ')]")
                      if e.get("name", "").startswith(f + ":")][0]
        p.set(nome_campo, parte.get("busca", parte["orgao"]))
        p.fire(trigger=f"{f}:btnPesquisarOrgaoPublico", label="pesquisar órgão")
        for pagina in range(1, 30):
            for tr in rows_with_text(p, f"//*[@id='{f}:orgaoPublicoList']//tr[contains(@class,'rich-table-row')]",
                                     parte["cnpj"]):
                link = tr.xpath(".//a[@onclick]")[0].get("id")
                log(f"      órgão: {text_of(tr)[:90]}")
                return link
            slider = [e for e in p.els(f"//input[starts-with(@name,'{f}:') and contains(@class,'rich-inslider-field')]")]
            if not slider:
                break
            nome_slider = slider[0].get("name")
            p.set(nome_slider, str(pagina + 1))
            p.fire(pred=lambda c: c.params.get("ajaxSingle") == nome_slider, label=f"página {pagina + 1}")
        raise Falha(f"órgão com CNPJ {parte['cnpj']} não encontrado na busca '{parte.get('busca')}'")

    def incluir_orgao(self, parte: dict, form_vincular: str, f: str):
        p = self.p
        log(f"    polo passivo: {parte['orgao']} ({parte['cnpj']})")
        self.abrir_vinculacao(form_vincular)
        self.escolher_tipo_da_parte("REU")
        link = self.buscar_orgao(f, parte)
        p.fire(owner=link, event="onclick", label="selecionar órgão")
        res = p.fire(trigger=f"{f}:btnInserirOrgPub", label="inserir órgão")
        self.checar_mensagens(res, "inserir órgão", fatal_se=r"erro|nao foi possivel|obrigatori")
        self.conferir_no_polo(parte["cnpj"], f, "o órgão não apareceu no polo depois de inserido")

    def incluir_participante(self, parte: dict):
        p = self.p
        log(f"    outros participantes: {parte['orgao']} ({parte['cnpj']}) como {parte['participacao']}")
        self.abrir_vinculacao("formVincularOutrosParticipantes")
        combo = "formPasso1AssociarParticipante:comboParticipacao"
        p.select_label(combo, parte["participacao"])
        p.fire(owner=combo, event="onchange", label="participação")
        f = "preCadastroParticipantePessoaFisicaForm"
        link = self.buscar_orgao(f, parte)
        p.fire(owner=link, event="onclick", label="selecionar órgão")
        res = p.fire(trigger=f"{f}:btnInserirOrgPub", label="inserir participante")
        self.checar_mensagens(res, "inserir participante", fatal_se=r"erro|nao foi possivel|obrigatori")
        self.conferir_no_polo(parte["cnpj"], f, "o participante não apareceu depois de inserido")

    def conferir_no_polo(self, cnpj: str, f: str, erro: str):
        """O CNPJ tem de aparecer FORA da lista de resultados da pesquisa de órgãos (que continua
        na tela depois da inserção e também mostra o CNPJ)."""
        p = self.p
        total = p.text().count(cnpj)
        na_busca = sum(LH.tostring(e, encoding="unicode").count(cnpj)
                       for e in p.els(f"//*[@id='{f}:orgaoPublicoList']"))
        if total - na_busca <= 0:
            raise Falha(erro)

    # 4. características -----------------------------------------------------------
    def caracteristicas(self):
        c = self.caso
        log("[4] Características")
        p = self.p
        self.tab("processoPrioridadeProcesso")
        f = "formAdicionarCaracteristicasProcesso"
        p.set(f"{f}:justicaGratuita:justicaGratuitaDecoration:justicaGratuitaSelectOneRadio",
              "true" if c["justica_gratuita"] else "false")
        p.set(f"{f}:tutelaLiminar:tutelaLiminarDecoration:tutelaLiminarSelectOneRadio",
              "true" if c["tutela_liminar"] else "false")
        p.set(f"{f}:valorCausa:valorCausaDecoration:valorCausa", c["valor_causa"])
        res = p.fire(trigger=f"{f}:salvaCaracteristicaProcessoButton", label="salvar características")
        self.checar_mensagens(res, "características", fatal_se=r"erro|invalido|obrigatori")
        log(f"    justiça gratuita={c['justica_gratuita']} tutela={c['tutela_liminar']} "
            f"valor={c['valor_causa']}")
        g = "formAddPrioridadeProcesso"
        for prio in c.get("prioridades", []):
            sel = f"{g}:prioridadeProcesso:prioridadeProcessoDecoration:prioridadeProcesso"
            p.select_label(sel, prio)
            p.fire(owner=sel, event="onchange", label="prioridade")
            res = p.fire(trigger=f"{g}:save", label="salvar prioridade")
            self.checar_mensagens(res, "prioridade", fatal_se=r"erro|nao foi possivel")
            log(f"    prioridade: {prio}")

    # 5. documentos -------------------------------------------------------------------
    def cid(self) -> str:
        v = self.p.value("cid")
        if not v:
            raise Falha("cid da conversa não encontrado no formulário de upload")
        return v

    def documentos(self):
        log("[5] Petição inicial e anexos")
        p = self.p
        self.tab("novoAnexo")
        self.garantir_pdf()
        p.call_jsfunction("carregaProtocolarDocumentoBean", optional=True)
        self.enviar_principal()
        self.enviar_anexos()

    def enviar_principal(self):
        p = self.p
        d = self.caso["peticao_inicial"]
        p.select_label("cbTDDecoration:cbTD", d.get("tipo", "Petição Inicial"))
        p.set("ipDescDecoration:ipDesc", d["descricao"])
        p.set("raTipoDocPrincipal", "PDF")
        comp = "uploadDocumentoPrincipalDecoration:uploadDocumentoPrincipal"
        uid = str(random.random())
        url = (f"{PJE}/Processo/update.seam?_richfaces_upload_uid={uid}&{comp}={comp}"
               f"&_richfaces_upload_file_indicator=true&AJAXREQUEST=_viewRoot")
        campos = [(k, v) for k, v in p.form_fields("formularioUpload") if k != f"{comp}:file"]
        log(f"    principal: {d['arquivo'].name} ({d['arquivo'].stat().st_size // 1024} KB)")
        with open(d["arquivo"], "rb") as fh:
            r = self.http.post(url, data=campos, files=[(f"{comp}:file", (d["arquivo"].name, fh, "application/pdf"))],
                               headers={"Referer": p.url})
        if r.status_code != 200:
            raise Falha(f"upload do principal: HTTP {r.status_code}")
        p.apply_response(r)
        p.fire(context="onuploadcomplete", auto_js=False, label="upload concluído")
        res = p.call_jsfunction("gravarDocumentoPdf")
        self.checar_mensagens(res, "gravar principal", fatal_se=r"erro|nao foi possivel|invalido")
        lista = self.lista_assinaturas()
        if len(lista) < 1:
            raise Falha("o PJe não registrou a petição principal")
        p.call_jsfunction("carregaProtocolarDocumentoBean", optional=True)

    def enviar_anexos(self):
        p = self.p
        anexos = self.caso["anexos"]
        if not anexos:
            return
        inner = json.dumps([{"nome": a["arquivo"].name, "tamanho": a["arquivo"].stat().st_size,
                             "mime": "application/pdf"} for a in anexos], ensure_ascii=False)
        payload = json.dumps({"array": inner}, ensure_ascii=False, separators=(",", ":"))
        call = p.call_for(jsfunction="acaoAjaxAdicionarProcessoDocumento")
        p.submit(call, overrides={"jsonProcessoDocumento": payload}, auto_js=False,
                 label="adicionar anexos")
        p.call_jsfunction("carregaProtocolarDocumentoBean", optional=True)
        cid = self.cid()
        for i, a in enumerate(anexos, 1):
            nome = a["arquivo"].name                      # o navegador envia o nome original
            nome_pje = re.sub(r"\s+", " ", nome)          # o PJe guarda com espaços normalizados
            spans = p.els("//div[contains(@class,'dz-preview')]//span[@data-dz-name=$n]", n=nome_pje)
            if not spans:
                raise Falha(f"o PJe não criou a linha do anexo '{nome}'")
            preview = spans[0].xpath("ancestor::div[contains(@class,'dz-preview')][1]")[0]
            tipo = p.find_id(":tipoDoc", within=preview)
            desc = p.find_id(":descDoc", within=preview)
            p.select_label(tipo, a["tipo"])
            p.set(desc, a["descricao"])
            log(f"    anexo {i:02d}/{len(anexos)}: {nome} -> {a['tipo']} | {a['descricao']}")
            p.fire(owner=tipo, event="onchange", auto_js=False, label=f"tipo anexo {i}")
            # atualizaApplet(isUploadFinalizado()) deixa o botão assim enquanto há anexo pendente
            btn = p.el("btn-assinador")
            if btn is not None:
                btn.set("value", "Aguardando a classificação dos documentos")
            campos = p.form_fields_dropzone("formularioUpload")
            with open(a["arquivo"], "rb") as fh:
                r = self.http.post(f"{PJE}/seam/resource/upload?cid={cid}", data=campos,
                                   files=[("file[]", (nome, fh, "application/pdf"))],
                                   headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest",
                                            "Referer": p.url})
            try:
                resp = r.json()
            except ValueError:
                raise Falha(f"upload de '{nome}': resposta inesperada HTTP {r.status_code}")
            arq = [x for x in resp.get("arquivos", [])
                   if re.sub(r"\s+", " ", x.get("nome") or "") == nome_pje] or resp.get("arquivos", [{}])
            if str(arq[0].get("upload")).lower() != "true":
                raise Falha(f"o PJe recusou '{nome}': {arq[0].get('mensagem') or resp}")
            row = tipo.rsplit(":", 1)[0]
            p.fire(owner=f"{row}:commandLinkAtualizarComboTipoDocumento", event="onclick", auto_js=False,
                   label=f"atualizar tipo {i}")
            res = p.fire(owner=f"{row}:commandLinkGravar", event="onclick", auto_js=False,
                         label=f"gravar anexo {i}")
            self.checar_mensagens(res, f"gravar anexo {nome}", fatal_se=r"erro|nao foi possivel|invalido")
            p.call_jsfunction("carregaProtocolarDocumentoBean", optional=True)
        lista = self.lista_assinaturas()
        esperado = 1 + len(anexos)
        if len(lista) != esperado:
            raise Falha(f"o PJe registrou {len(lista)} documento(s); esperado {esperado}")

    def lista_assinaturas(self) -> list[dict]:
        m = re.search(r'function getUrlAssinaturas\(\)\s*\{\s*return\s*"([^"]*)"', self.p.text())
        if not m or not m.group(1).strip():
            return []
        out = []
        for item in m.group(1).split(","):
            kv = dict(x.split("=", 1) for x in item.split("&") if "=" in x)
            out.append({"id": kv.get("id"), "codIni": kv.get("codIni"),
                        "hash": kv.get("md5"), "isBin": kv.get("isBin")})
        return out

    def conferir_integridade(self) -> list[dict]:
        """Compara o MD5 de cada documento no PJe com o MD5 do PDF local."""
        lista = self.lista_assinaturas()
        if not lista:
            raise Falha("o PJe não listou nenhum documento do rascunho (lista de assinatura vazia)")
        locais = [self.caso["peticao_inicial"], *self.caso["anexos"]]
        hashes_locais = {md5(d["arquivo"]): d for d in locais}   # sem repetição (carregar_caso)
        log("\n  Documentos no rascunho (MD5 do PJe x arquivo local):")
        for item in lista:
            d = hashes_locais.get(item["hash"])
            log(f"    id {item['id']}: {'OK  ' + d['arquivo'].name if d else 'SEM CORRESPONDÊNCIA LOCAL (md5 no PJe ' + item['hash'] + ')'}")
        faltando = [d["arquivo"].name for h, d in hashes_locais.items()
                    if h not in {i["hash"] for i in lista}]
        if faltando:
            raise Falha("documentos locais sem documento idêntico no PJe (o PDF local ou o do PJe "
                        "foi alterado depois do envio): " + ", ".join(faltando))
        sobrando = [i["id"] for i in lista if i["hash"] not in hashes_locais]
        if sobrando or len(lista) != len(locais) or len({i["hash"] for i in lista}) != len(lista):
            raise Falha(f"o rascunho tem {len(lista)} documento(s), o caso tem {len(locais)}; "
                        f"ids sem correspondência local ou repetidos: {sobrando}")
        if lista[0]["hash"] != md5(self.caso["peticao_inicial"]["arquivo"]):
            raise Falha("o 1º documento do PJe (a petição principal) não é o PDF de 'peticao_inicial'")
        return lista

    # 6. resumo (aba Protocolar) --------------------------------------------------------
    def resumo(self) -> str:
        self.tab("informativo")
        t = texto_visivel(self.p.el("tabPanel") if self.p.el("tabPanel") is not None else self.p.doc)
        i = t.find("Competência")
        trecho = t[i:] if i >= 0 else t
        trecho = re.split(r"\bDocumentos\b", trecho)[0]
        return trecho[:8000]

    # 7. assinar e protocolar --------------------------------------------------------------
    def assinar(self):
        import certificado
        log("[7] Assinatura dos documentos")
        p = self.p
        if p.el("formularioUpload") is None:
            raise Falha("a aba de documentos não está aberta (rode preparar_assinatura antes); NÃO assinei")
        if p.value("raTipoDocPrincipal") != "PDF":
            raise Falha("a petição principal não está no modo PDF; NÃO assinei")
        res = p.call_jsfunction("prepararParaAssinar", auto_js=False)
        if (res.data or "").strip("' ") != "sucesso":
            self.checar_mensagens(res, "preparar assinatura")
            raise Falha(f"o PJe não liberou a assinatura (data={res.data!r})")
        try:
            lista = self.conferir_integridade()
        except Falha as e:
            raise Falha(f"a lista a assinar não é exatamente a dos PDFs do caso; NÃO assinei ({e})")
        texto = p.text()
        up = re.search(r'"uploadUrl"\s*:\s*"([^"]+)"', texto)
        alg = re.search(r'"algoritmoAssinatura"\s*:\s*"([^"]+)"', texto)
        if not up or not lista:
            raise Falha("não achei uploadUrl/lista de documentos para assinar")
        if alg and alg.group(1) != "ASN1MD5withRSA":
            raise Falha(f"algoritmo de assinatura inesperado: {alg.group(1)}")
        log(f"    {len(lista)} documento(s); o token pode pedir o PIN...")
        thumb = getattr(self.http, "pje_cert_thumb", None)   # o mesmo certificado do login
        ass = certificado.assinar("hash", [bytes.fromhex(i["hash"]) for i in lista], thumb=thumb)
        cadeia = ass.pkipath_b64
        url = PJE + up.group(1)
        respostas: set[str] = set()
        for item, sig in zip(lista, ass.assinaturas):
            r = self.http.post(url, data={"assinatura": sig, "cadeiaCertificado": cadeia,
                                          "id": item["id"], "codIni": item["codIni"],
                                          "hash": item["hash"], "isBin": item["isBin"]},
                               allow_redirects=False)
            corpo = (r.text or "").strip()
            ruim = (r.status_code != 200
                    or re.search(r"erro|exception|falha|n[ãa]o foi poss|inv[áa]lid|j[áa] assinad", corpo[:600], re.I)
                    or re.search(r"<form|login|<html", corpo[:2000], re.I))
            if ruim:
                raise Falha(f"envio da assinatura do doc {item['id']} recusado: HTTP {r.status_code} "
                            f"{corpo[:300]!r}")
            self.assinaturas_enviadas += 1
            if corpo[:120] not in respostas:          # registra a(s) resposta(s) de sucesso do PJe
                respostas.add(corpo[:120])
                log(f"    (resposta do PJe ao envio: {corpo[:120]!r})")
            log(f"    assinado e enviado: doc {item['id']}")
        res = p.call_jsfunction("concluirPadrao")
        self.checar_mensagens(res, "concluir assinatura", fatal_se=r"erro|nao foi possivel|invalid")
        self.checar_assinados(res)

    def checar_assinados(self, res):
        """Trava: só segue para o protocolo se o concluirPadrao re-renderizou a área de documentos
        (sinal positivo de que o PJe processou a conclusão) e ela não lista mais pendências."""
        if "divArquivos" not in (res.update_ids or []):
            raise Falha("o PJe não confirmou a conclusão da assinatura (área de documentos não "
                        "atualizada); NÃO protocolei")
        pendentes = self.lista_assinaturas()
        if pendentes:
            raise Falha(f"o PJe ainda lista {len(pendentes)} documento(s) sem assinatura "
                        f"(ids {[i['id'] for i in pendentes][:5]}...); NÃO protocolei")
        log("    PJe: nenhum documento pendente de assinatura.")

    def protocolar(self) -> str:
        log("[8] Protocolar")
        p = self.p
        self.tab("informativo")
        self.protocolo_enviado = True    # daqui em diante, qualquer erro = resultado INCERTO
        res = p.fire(trigger="formBotoesAcao:btnProtocolar", auto_js=False, label="PROTOCOLAR")
        t = texto_visivel(p.doc)
        m = re.search(r"Processo distribu[ií]do com o n[uú]mero\s+([\d.\-]+)\s+para o [óo]rg[ãa]o\s+(.{3,80}?)\.", t)
        if not m:
            self.checar_mensagens(res, "protocolo")
            raise Falha("não encontrei a confirmação de distribuição na resposta do PJe")
        return f"{m.group(1)} — {m.group(2)}"


# ── execução ───────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("caso", type=Path)
    ap.add_argument("--continuar", metavar="ID_PROCESSO",
                    help="retoma um rascunho já montado (confere os documentos e segue para assinar)")
    ap.add_argument("--ensaio", action="store_true",
                    help="monta o rascunho completo e para (não assina, não protocola)")
    ap.add_argument("--sem-janela", action="store_true",
                    help="tudo pelo terminal (OTP, confirmação e avisos), sem janelas")
    a = ap.parse_args(argv)
    if a.sem_janela:
        import os
        os.environ["PJE_SEM_JANELA"] = "1"
    import janela

    def avisar(titulo: str, msg: str, erro: bool = False):
        if janela.disponivel():
            try:
                janela.aviso(titulo, msg, erro=erro)
            except Exception as ex:          # a janela nunca pode derrubar o resultado
                log(f"(não consegui abrir a janela de aviso: {ex})")

    pet = None
    etapa = "carregar o caso"
    try:
        caso = carregar_caso(a.caso)
        log(f"Caso: {caso.get('titulo', a.caso.stem)} — 1 principal + {len(caso['anexos'])} anexos")

        import login
        etapa = "login"
        http = login.nova_sessao()
        login.login(http, cpf=caso.get("cpf_advogado"))

        pet = Peticionador(http, caso)
        etapa = "montar e conferir o rascunho"
        if a.continuar:
            pet.abrir_rascunho(re.sub(r"\D", "", a.continuar))
        else:
            pet.dados_iniciais()
            pet.assunto()
            pet.partes()
            pet.caracteristicas()
            pet.documentos()
        resumo = formatar_resumo(pet.resumo())
        log("\n[5] Resumo do PJe (aba Protocolar):\n" + resumo)
        lista = pet.preparar_assinatura()
        docs = [caso["peticao_inicial"], *caso["anexos"]]
        conferencia = (f"{len(lista)} documento(s) no PJe, cada um idêntico ao PDF da pasta (MD5):\n"
                       + "\n".join(f"  {k:02d}. {d['arquivo'].name}" for k, d in enumerate(docs)))

        log(f"\nRascunho pronto: idProcesso={pet.id_processo} (em 'Processos não protocolados').")
        if a.ensaio:
            log("Modo --ensaio: nada foi assinado nem protocolado.")
            avisar("Ensaio concluído — nada foi assinado nem protocolado",
                   f"Rascunho idProcesso={pet.id_processo} em 'Processos não protocolados'.\n\n"
                   f"{resumo}\n\n{conferencia}\n\nPara protocolar: --continuar {pet.id_processo}")
            return 0

        detalhes = (f"Rascunho idProcesso={pet.id_processo}\n\n{resumo}\n\n{conferencia}\n\n"
                    "Ao confirmar: o certificado assina os documentos (o token pode pedir o PIN), "
                    "as assinaturas são enviadas e, só se o PJe não listar nenhum documento "
                    "pendente, o processo é protocolado.")
        resp = confirmar("\nDigite PROTOCOLAR para assinar e protocolar agora (Enter sai sem protocolar): ",
                         detalhes, pet.id_processo or "")
        if resp.strip() != "PROTOCOLAR":
            log("Saindo sem assinar nem protocolar. O rascunho continua no PJe.")
            avisar("Nada foi protocolado",
                   f"Você saiu sem confirmar. O rascunho idProcesso={pet.id_processo} continua em "
                   "'Processos não protocolados'.")
            return 0
        etapa = "assinar e protocolar"
        pet.assinar()
        numero = pet.protocolar()
    except BaseException as e:            # inclui Ctrl+C: o estado tem de ser descrito
        interrompido = isinstance(e, KeyboardInterrupt)
        if not interrompido and not isinstance(e, Exception):
            raise
        tipo = "" if isinstance(e, (Falha, A4JError)) or type(e).__name__ == "LoginError" else \
            f"[{type(e).__name__}] "
        motivo = "interrompido pelo usuário (Ctrl+C)" if interrompido else f"{tipo}{e}"
        idp = pet.id_processo if pet else None
        if pet and pet.protocolo_enviado:
            titulo = "RESULTADO INCERTO — o protocolo pode ter sido feito"
            texto = (f"{motivo}\n\nO botão Protocolar JÁ FOI ENVIADO ao PJe para o rascunho "
                     f"idProcesso={idp}. Confira no PJe (acervo / Processos não protocolados) ANTES "
                     "de tentar de novo: repetir pode protocolar a mesma inicial duas vezes.")
            codigo = 3
        elif pet and pet.assinaturas_enviadas:
            titulo = f"Falha ao {etapa} — assinatura INCOMPLETA"
            texto = (f"{motivo}\n\n{pet.assinaturas_enviadas} documento(s) já foram assinados no "
                     f"rascunho idProcesso={idp}; o processo NÃO foi protocolado. Conclua pelo "
                     "navegador (Assinar documento(s) e Protocolar) ou confira antes de usar --continuar.")
            codigo = 1
        else:
            titulo = f"Falha ao {etapa}"
            texto = motivo + (f"\n\nNada foi assinado nem protocolado. O rascunho idProcesso={idp} "
                              "continua em 'Processos não protocolados'." if idp else
                              "\n\nNada foi assinado nem protocolado.")
            codigo = 130 if interrompido else 1
        log(f"\nFALHA: {titulo}\n{texto}")
        avisar(titulo, texto, erro=True)
        return codigo
    log(f"\nPROTOCOLADO: {numero}")
    avisar("Processo protocolado", f"Processo distribuído: {numero}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
