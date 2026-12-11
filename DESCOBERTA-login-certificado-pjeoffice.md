# Login por certificado digital no PJe via PJe Office — mapa do fluxo `sso.autenticador`

**Data:** 2026-09-02
**Contexto de validação:** login A3 no PJe TRF5 1º grau (`pje-trf5-1g`), capturado em HAR
(`Desktop/integracao-judicial/explora-login-certificado-pjeOffice/har.har`) + engenharia
reversa de `pjeoffice-pro.jar` (PJe Office Pro **2.5.16**) + log de execução real
(`~/.pjeoffice-pro/pjeoffice-pro.log`) + captura ao vivo da página de login (2026-09-02).

**Docs relacionadas:**
- [experimento-sso-certificado/](experimento-sso-certificado/README.md) — kit de teste empírico (este plano, executável)
- [CRUZAMENTO-PDPJ-MNI.md](CRUZAMENTO-PDPJ-MNI.md) — leitura via PDPJ (já implementada)
- `supabase/functions/pje-auth/index.ts` — login atual (CPF+senha+OTP → JSESSIONID/JWT)

---

## TL;DR

O login por certificado **não usa o certificado para "logar"** no sentido tradicional.
O certificado executa **uma única operação criptográfica**: assinar uma frase-desafio
curta com `MD5withRSA`. Todo o resto é orquestração de formulário.

Sequência real:

1. A página de login do Keycloak renderiza um botão **"CERTIFICADO DIGITAL"** com
   `onclick="autenticar('<codigoSeguranca>', '<mensagem>')"`. A `mensagem` é um valor
   **gerado no cliente** (padrão `Math.random()`, ex. `0.4000812920025083`) — **o servidor
   não emite nonce**. O `codigoSeguranca` (344 chars) é emitido pelo servidor.
2. O JS (`pjeOffice.js`) pinga o assinador local em `http://localhost:8800/pjeOffice/`
   (via `<img>`), depois manda a tarefa por `GET localhost:8800/pjeOffice/requisicao/?r=<JSON>`.
3. O **PJe Office (Java, local)** assina a `mensagem` com o A3 e faz **POST server-to-server**
   para `<servidor>/pjeoffice-rest`, carregando os cookies da auth-session do Keycloak.
   Payload: `{ uuid, mensagem, assinatura(base64), certChain(base64) }`.
4. No sucesso, o JS grava o `uuid` no campo escondido `pjeoffice-code` e **submete o form**
   de login para `login-actions/authenticate`.
5. O Keycloak correlaciona `pjeoffice-code` == `uuid` com a assinatura já entregue no
   `/pjeoffice-rest` (mesma auth-session via cookies), valida a cadeia ICP-Brasil, confere
   que o CPF do certificado bate com a conta e autentica.

**Consequência estratégica:** o papel do certificado é `sign(mensagem) -> { assinatura64,
cadeiaCertificado64 }`. Isso é **reproduzível fora do PJe Office** — por um agente próprio
com A3 local (signer4j, MIT) **ou**, se o servidor aceitar a entrega out-of-band, por uma
**API de certificado em nuvem**. A pergunta empírica que decide o produto está na seção
[Teste empírico](#teste-empirico).

---

## Fluxo detalhado (com endpoints e campos reais)

### Passo 1 — página de login (render server-side)

```
GET https://sso.cloud.pje.jus.br/auth/realms/pje/protocol/openid-connect/auth
    ?response_type=code&client_id=pje-trf5-1g
    &redirect_uri=https://pje1g.trf5.jus.br/pje/login.seam
    &state=<uuid>&login=true&scope=openid
```

Resposta 200 HTML. Cookies setados: `AUTH_SESSION_ID`, `AUTH_SESSION_ID_LEGACY`,
`KC_RESTART`, `AWSALB`/`AWSALBCORS`. No HTML:

- `<form id="loginForm" action=".../login-actions/authenticate?session_code=…&execution=…&client_id=…&tab_id=…" method="post">`
- inputs: `username`, `password`, hidden `pjeoffice-code`, hidden `phrase`
- `<input type="button" ... onclick="autenticar('<codigoSeguranca 344ch>', '<mensagem>')" value="CERTIFICADO DIGITAL"/>`

### Passo 2 — descoberta/tarefa no assinador local

`pjeOffice.js` (servido pelo Keycloak em `/auth/resources/*/login/pje-v2/js/pjeOffice.js`):

```js
// disponibilidade
image.src = "http://localhost:8800/pjeOffice/?&u=" + Date.now();
// execução (r = encodeURIComponent(JSON))
image.src = "http://localhost:8800/pjeOffice/requisicao/?r=" + r + "&u=" + Date.now();
```

`r` (JSON) montado por `autenticar()`:

```json
{
  "sessao": "<document.cookie do domínio sso.cloud.pje.jus.br>",
  "aplicacao": "PJe",
  "servidor": "https://sso.cloud.pje.jus.br/auth/realms/pje",
  "codigoSeguranca": "<token 344ch emitido pelo servidor>",
  "tarefaId": "sso.autenticador",
  "tarefa": { "enviarPara": "/pjeoffice-rest", "mensagem": "<challenge>", "token": "<uuidv4>" }
}
```

O `onload` do `<img>` checa `this.width == 2` (erro) senão sucesso, e então grava
`document.getElementById('pjeoffice-code').value = token; document.forms[0].submit();`

### Passo 3 — assinatura + POST server-to-server (o PJe Office faz, não o browser)

Do bytecode (`PjeAuthenticatorTask`, `PjeSSOAuthenticatorTask$SSOPayload`, `PJeJsonClient`)
e do log real:

- Assina `mensagem.getBytes()` com **`MD5withRSA`** (log: *"Assinando o conteúdo.
  Algoritmo: 'MD5WITHRSA'"*), via signer4j:
  `loginToken().signerBuilder().usingAlgorithm(MD5withRSA).usingLock(tokenLock).build().process(bytes)`
  gerando `ISignedData` com `getSignature64()` e `getCertificateChain64()`.
- Antes do POST há um **GET de negociação de versão** para `<servidor>/pjeofficepro?…`
  que **404 no TRF5** (log: *"Backend … considerado desatualizado"*) e é tolerado.
- POST final para `<servidor>/pjeoffice-rest` (i.e.
  `https://sso.cloud.pje.jus.br/auth/realms/pje/pjeoffice-rest`), com header `Cookie`
  = a `sessao` recebida, e campo/erro de `versao` (`PjeVersion.CURRENT` = 2.5.16).
  Corpo (POJO `SSOPayload` serializado): `uuid`, `mensagem`, `assinatura`, `certChain`.

> ⚠️ O corpo/headers exatos do POST `/pjeoffice-rest` **não estão no HAR** (é chamada
> Java->servidor, fora do browser). Os nomes de campo acima vêm do bytecode e são a
> **hipótese a confirmar** no teste empírico (Experimento A/B).

### Passo 4 — submit do form Keycloak

```
POST .../login-actions/authenticate?session_code=…&execution=…&client_id=…&tab_id=…
Content-Type: application/x-www-form-urlencoded

username=<CPF>&password=<senha>&pjeoffice-code=<uuid>&phrase=
```

No HAR do TRF5 este realm ainda exigiu **senha** (form com `username`+`password`) e depois
um segundo POST com **`otp`** (TOTP) -> 302 com `code` -> `login.seam` -> sessão PJe.
Ou seja, TRF5 1G = **senha + certificado + OTP**. (Outros realms/tribunais podem exigir
só o certificado — a verificar.)

> **Correção (11/12/2026):** o usuário não digita CPF nem senha, só clica em CERTIFICADO
> DIGITAL. Os valores nas capturas vinham do **preenchimento automático do navegador** (o
> `document.forms[0].submit()` leva o que estiver nos campos).
> **Confirmado em 11/12/2026** (`peticionamento/login.py`): com `username` e `password` VAZIOS
> + `pjeoffice-code`, o SSO aceita e vai direto ao OTP. TRF5 1G = **certificado + OTP**.
> Atenção: o fluxo tem de começar em `pje1g.trf5.jus.br/pje/login.seam` (o PJe cria
> `JSESSIONID`/`OAuth_Token_Request_State` e gera o `state`); indo direto ao SSO com `state`
> próprio, o SSO devolve o `code` mas o PJe não abre a sessão.

---

## Modelo de segurança do PJe Office (`PjeSecurityAgent`)

A trava que impede um site qualquer de assinar com o token é **local, no PJe Office**:

- `servidor` deve ser **HTTPS**; o host deve casar com uma lista de domínios
  (`MATCHING_DOMAINS`, na prática `*.jus.br`).
- `codigoSeguranca` deve ser um código **"fornecido pelo CNJ"** e vinculado ao
  `servidor`+`aplicacao`. Sem isso: *"Acesso não autorizado ao site '…'. O nome da
  aplicação informado (…) ou este endereço não faz(em) parte do código de segurança
  fornecido pelo CNJ."*
- O usuário pode liberar sites manualmente em **"Segurança > Sites autorizados"**
  (persistido em `preflight.list`, opções `AWAYS`/`NEVER`/`AT_THIS_TIME`).
- Loopback tratado à parte (`isLoopbackEndpoint`).

**Implicação:** o PJe Office **oficial** só assina para servidores `jus.br` autorizados por
código CNJ. Não dá para apontá-lo para o backend do Égide. Essa checagem é do assinador,
**não do servidor** do CNJ — um agente próprio ou um script não passa por ela.

---

## Dois caminhos de produto

| | A — cavalgar o PJe Office oficial | B — agente próprio ("Égide Office") |
|---|---|---|
| Como | automatizar o browser no fluxo real do PJe | daemon local em signer4j (MIT) |
| Assina com | A3 plugado na máquina | A3/A1 local |
| Amarração | preso ao fluxo/domínio CNJ | política de origem é sua |
| Robustez | frágil (automação de tela) | serviço estável, contrato seu |
| Instalação | PJe Office já instalado | um instalador seu |

**signer4j** ([l3onardo-oliv3ira/signer4j](https://github.com/l3onardo-oliv3ira/signer4j)):
licença **MIT**, Java 8, deps BouncyCastle (`bcmail-jdk15on` 1.68) + JNA. Suporta A1
(PKCS#12) e A3 (PKCS#11), expõe `getSignature64()` e `getCertificateChain64()`. É a MESMA
lib embutida no PJe Office (`com.github.signer4j`, v2.6.0-SNAPSHOT). Alternativa:
[demoiselle/signer](https://github.com/demoiselle/signer) (Apache-2.0).

**Ambiente do A3 nesta máquina** (`~/.pjeoffice-pro/pjeoffice-pro.config`):
`list.a3=C:\Windows\System32\aetpkss1.dll` (driver **AET SafeSign** PKCS#11),
`auth.strategy=ONE_TIME` (PIN uma vez por sessão, habilita assinatura em lote).

---

## Teste empírico

**Pergunta que decide o produto:** o servidor do CNJ aceita a assinatura da frase-desafio
entregue por **outra via** que não o PJe Office (localhost:8800)? Se sim, o passo de
assinatura pode migrar para **API de certificado em nuvem** e o produto vira 100% nuvem,
sem instalar nada.

Kit executável e estágios em **[experimento-sso-certificado/](experimento-sso-certificado/README.md)**:

- **Experimento A — captura da verdade.** Confirmar o corpo/headers reais do POST
  `/pjeoffice-rest` (via proxy MITM ou verbose), removendo a inferência do bytecode.
- **Experimento B — replay out-of-band (A3).** Assinar a `mensagem` com o A3 **fora** do
  PJe Office (PKCS#11 via `aetpkss1.dll`), POSTar em `/pjeoffice-rest`, submeter o form.
  Prova se o transporte é desacoplado do assinador oficial.
- **Experimento C — trocar a fonte da assinatura por nuvem.** Igual ao B, assinatura vinda
  de API de certificado em nuvem (BirdID/NeoID). Prova a viabilidade do produto sem instalar.

---

## Contrato do `/pjeoffice-rest` — CONFIRMADO E VALIDADO (2026-09-02, Experimento B)

**RESULTADO: login por certificado ACEITO fora do PJe Office, fim a fim.** A assinatura foi
gerada via MSCAPI (.NET, a partir do A3 na loja do Windows), entregue por um cliente HTTP
Node comum — sem o assinador oficial em `localhost:8800` — e o Keycloak fechou o login.

Fluxo validado:
1. `POST /pjeoffice-rest` (JSON) -> **HTTP 204** (aceito).
2. `POST /login-actions/authenticate` com `username`+`password`+`pjeoffice-code` -> 200 (pede OTP).
3. `POST` do `otp` -> **302** para `pje1g.trf5.jus.br/pje/login.seam?...&code=...` (sucesso).

Contrato do endpoint (Quarkus, modelo `br.jus.pje.pjeoffice.models.SignatureData`):

| campo | conteúdo |
|---|---|
| `uuid` | o mesmo uuid gravado depois em `pjeoffice-code` (correlação por auth-session cookie) |
| `mensagem` | a frase-desafio (client-side, ex. `0.4542...`) |
| `assinatura` | **base64(MD5withRSA(mensagem))** — 256 bytes p/ RSA-2048 |
| `certChain` | **base64 de um CertPath "PkiPath"** — ver abaixo |

**Formato do `certChain` (confirmado pelo código-fonte MIT do signer4j):**
`getCertificateChain64()` = `base64( Certificates.toByteArray(chain) )`, e
`toByteArray` = `CertificateFactory.generateCertPath(chain).getEncoded("PkiPath")`.
**PkiPath = uma SEQUENCE DER de certificados, ordenada da RAIZ para a FOLHA.** Não é PEM,
nem DER solto, nem DER concatenado (esses davam `Empty input` / `invalid base64`). No teste,
a variante `pkipath-root-first` (raiz→folha, 4 certs, 7001 bytes) foi a aceita.

> Implicação: qualquer signatário capaz de produzir `MD5withRSA(mensagem)` + o `PkiPath`
> pode autenticar. Isso inclui, em tese, uma **API de certificado em nuvem** (Experimento C),
> desde que ela exponha assinatura com MD5 sobre um desafio arbitrário — o ponto a validar.
>
> **Atualização:** teste `SHA256withRSA` REJEITADO ("Não foi possível validar seu
> Certificado Digital"). O servidor **fixa MD5withRSA** para o desafio de login.

## Incertezas em aberto (atualizado)

1. ~~Corpo/headers e nomes de campo do `/pjeoffice-rest`~~ **CONFIRMADO**.
2. ~~Formato do `certChain`~~ **CONFIRMADO**: base64 de CertPath PkiPath (raiz→folha).
3. ~~Servidor verifica a `assinatura`~~ **CONFIRMADO** (204 + login fechou).
4. **Algoritmo do desafio:** **CONFIRMADO que o servidor EXIGE `MD5withRSA`.** Teste com
   `SHA256withRSA` (2026-09-02): `/pjeoffice-rest` aceitou o parse (204), mas o login foi
   recusado com *"Não foi possível validar seu Certificado Digital"* e a página de login
   re-renderizou. Logo, o produto **100% nuvem depende** de a API do provedor conseguir
   produzir `MD5withRSA` (assinar um hash MD5 / aceitar o OID MD5 `1.2.840.113549.2.5` no
   modo RAW). A assinatura de DOCUMENTOS da petição, porém, é CAdES/SHA-256 — isso a nuvem
   faz nativamente; só o **desafio de login** é preso a MD5. **Experimento C** = validar
   o RAW+MD5 no BirdID (precisa de conta).
5. Neste realm (TRF5 1G) o login combina **senha + certificado + OTP**; o certificado é
   fator adicional, não substituto da senha. Confirmar por tribunal.

## Assinatura de DOCUMENTO — `cnj.assinadorHash` (2026-09-02)

Capturado ao assinar um documento pendente no PJe TRF5 1G
(`assinaDocumento.seam?idProcessoDocumento=…&idProcessoDocumentoBin=…`). Fluxo:

1. O documento **já existe no PJe como pendente** (foi enviado antes). A tela de assinatura
   é aberta por `idProcessoDocumento` + `idProcessoDocumentoBin`.
2. O browser chama `localhost:8800/pjeOffice/requisicao/?r=<JSON>` com `tarefaId:
   "cnj.assinadorHash"`. Estrutura da tarefa:
   - `servidor`: `https://pje1g.trf5.jus.br/pje`  ·  `sessao`: cookies do PJe (ROUTER_ID, JSESSIONID…)
   - `codigoSeguranca`: 344ch (código CNJ)
   - `algoritmoAssinatura`: **`ASN1MD5withRSA`** — assina o hash embrulhado no DigestInfo ASN.1 (MD5).
   - `uploadUrl`: `/arquivoAssinadoUpload.seam?action=assinaDocumentoCadeadoAction&cid=<conv>&mo=P`
   - `arquivos[]`: `{ id, codIni, hash (MD5, 16 bytes/32 hex), isBin }` — o PJe **entrega o hash pronto**.
3. O PJe Office assina o hash (RSA sobre DigestInfo MD5) e faz **POST server-to-server** para
   o `uploadUrl` (não aparece no HAR do browser). Depois, postbacks JSF a4j em
   `assinaDocumento.seam` só atualizam a tela.

**Consequências:**
- **Documento também usa MD5** (`ASN1MD5withRSA`), consistente com o login. Reforça que a via
  em nuvem precisa de um provedor que assine MD5/hash cru; A1 próprio (ou agente local) faz sem atrito.
- Como o PJe entrega o **hash**, o assinador usa "sign hash" (ex. .NET `RSA.SignHash(md5, MD5, Pkcs1)`),
  não "sign data". Adaptação trivial do nosso assinador.
- **Diferença do login:** aqui é **Seam/JSF legado** (conversa `cid`, `ViewState`), então o
  entorno (subir o documento, finalizar/protocolar) é preso ao estado da UI, mais frágil que o
  Keycloak limpo do login. Automação headless do peticionamento completo é mais trabalho.

**O que ESTE HAR NÃO cobre (a capturar depois):** (a) o **upload da peça** ao PJe (criar o
documento pendente) e (b) o passo de **finalizar/protocolar**. Este HAR começa com o documento
já pendente. O pipeline completo é: subir peça → assinar hash → finalizar.

## Peticionamento (intermediária) — upload + classificação (2026-09-02)

Capturado no processo 0035373-55.2026.4.05.8100 (TRF5 1G), tela
`Processo/ConsultaProcesso/Detalhe/listProcessoCompletoAdvogado.seam`. Pipeline completo:

1. **Upload do arquivo:** `POST /pje/seam/resource/upload?cid=<conv>` em **multipart/form-data**.
   Partes relevantes: `file[]` (o PDF), `cbTDDecoration:cbTD` (tipo doc), `ipDescDecoration:ipDesc`
   (descrição), `raTipoDocPrincipal`, `mimes`/`mimesEhSizes` (mimetypes e tamanhos aceitos),
   `quantidadeProcessoDocumento`, `javax.faces.ViewState`, `cid`.
   Resposta JSON: `{"arquivos":[{"upload":"True","nome":"<arquivo>.pdf"}],"requisicao":"True"}`.
2. **Classificação (selo verde):** postbacks a4j JSF em `listProcessoCompletoAdvogado.seam`:
   `acaoAjaxAdicionarProcessoDocumento` (adiciona à lista), `j_id1151:0:tipoDoc` + `descDoc` +
   `commandLinkAtualizarComboTipoDocumento` + `commandLinkGravar` (grava → cria o
   `idProcessoDocumento` pendente), `jsonProcessoDocumento` (metadados). `divMovimentarPoll:poll`
   acompanha o status.
3. **Assinar (lote):** `assinaDocumento.seam` → `cnj.assinadorHash` com **`arquivos[]`** (todos os
   hashes de uma vez) → PJe Office → upload para `arquivoAssinadoUpload.seam`. Ver seção anterior.

### Veredito de engenharia (importante)

Tudo, menos o upload multipart e a assinatura no PJe Office, é **JSF/Seam legado**: postbacks com
`javax.faces.ViewState` (muda a cada passo), `cid` (id de conversa) e ids dinâmicos `j_id####`
(mudam por versão/render). **Não há REST limpo de peticionamento** neste PJe 1G. Consequências:

- **Replay headless é frágil.** Reproduzir a conversa JSF exige carregar a página, extrair
  ViewState/cid/ids a cada passo e reenviar — quebra quando o tribunal atualiza a tela. É
  exatamente por isso que o mercado (ex. task.doc9) usa **RPA/navegador**, não API.
- **Os primitivos de certificado (login e `cnj.assinadorHash`) são limpos e reproduzíveis** fora
  do PJe Office — isso é nosso. A parte frágil é a **navegação** JSF em volta.
- **Caminho robusto:** automação de navegador (Playwright) dirigindo o fluxo real, usando nossos
  primitivos para logar e assinar sem PJe Office; OU migrar para o **peticionamento por API da
  PDPJ** onde/quando disponível (plataforma nova, sem JSF).

## Fontes de evidência

- HAR: `Desktop/integracao-judicial/explora-login-certificado-pjeOffice/har.har` (67 entries)
- `pjeoffice-pro.jar` 2.5.16 — classes: `PjeSSOAuthenticatorTask(+$SSOPayload)`,
  `PjeAuthenticatorTask`, `TarefaAutenticadorReader`, `PjeTaskReader` (enum `SSO_AUTENTICADOR`,
  `CNJ_ASSINADOR`, `CNJ_CERTCHAIN`…), `PJeJsonClient`/`PjeWebClient`, `PjeSecurityAgent`.
- Log: `~/.pjeoffice-pro/pjeoffice-pro.log` (execuções 2026-08-13 e 2026-09-02).
- Fontes externas: [signer4j (MIT)](https://github.com/l3onardo-oliv3ira/signer4j),
  [demoiselle/signer (Apache-2.0)](https://github.com/demoiselle/signer),
  [pjecnj/PJeOffice](https://github.com/pjecnj/PJeOffice).
