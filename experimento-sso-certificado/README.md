# Experimento — login SSO por certificado fora do PJe Office

Objetivo: responder empiricamente **"o servidor do CNJ aceita a assinatura da frase-desafio
entregue por outra via que não o PJe Office (localhost:8800)?"**. Se sim, o passo de
assinatura pode migrar para **certificado em nuvem** e o produto vira 100% nuvem.

Contexto e mapa do fluxo: [../DESCOBERTA-login-certificado-pjeoffice.md](../DESCOBERTA-login-certificado-pjeoffice.md).

> **Escopo.** Este kit usa **o seu próprio certificado, o seu login e a sua conta** no PJe,
> para fins de interoperabilidade/produto. Não coleta dados de terceiros. Ele fala com um
> serviço de governo em nome do titular — rode com parcimônia (sem laços de retry) e não
> versione segredos (`state.json`, PIN, senha, cookies estão no `.gitignore`).

## Pré-requisitos

- **Node 26+** (já instalado) para 01/03/04.
- **PowerShell 7 (`pwsh`) + .NET** para o assinador MSCAPI recomendado (já presente: .NET 10).
- Token A3 plugado. Nesta máquina o certificado (`AC OAB G3`, válido até 2028-12-15) já está
  na loja do Windows (`Cert:\CurrentUser\My`), que é o caminho `NATIVE`/MSCAPI que o PJe Office usa.
- `npm install` só é necessário para a variante PKCS#11 (`02-sign-a3.mjs`); o assinador
  recomendado (`02-sign-mscapi.ps1`) não precisa de dependência nativa.

```
cd docs/integracao-judicial/experimento-sso-certificado
npm install    # opcional (só p/ a variante PKCS#11)
```

## Variáveis de ambiente (não commitar)

| var | uso |
|---|---|
| `PJE_AUTH_URL` | (opcional) override da URL de `auth`; default = TRF5 1G |
| `PJE_CLIENT_ID` | default `pje-trf5-1g` |
| `PJE_REDIRECT_URI` | default `https://pje1g.trf5.jus.br/pje/login.seam` |
| `PJE_CPF` | CPF (username) |
| `PJE_SENHA` | senha do PJe (se o realm exigir) |
| `PJE_A3_PIN` | PIN do token (senão é solicitado no terminal) |
| `PKCS11_LIB` | default `C:\\Windows\\System32\\aetpkss1.dll` |
| `PJE_OTP` | (opcional) código TOTP; senão é solicitado na hora |

## Estágios

### Experimento A — fixar o contrato do `/pjeoffice-rest` (primeiro)

O corpo exato do POST que o PJe Office faz para `/pjeoffice-rest` **não aparece no HAR**
(é chamada Java->servidor). Três formas de obter a verdade, da mais fiel à mais leve.

**1. Proxy MITM do seu próprio tráfego (mais fiel).** Interceptar o HTTPS que o SEU PJe
Office emite, na SUA máquina, para ler o request real. Passo a passo:

```
# a) suba o proxy e grave os fluxos
mitmdump -w captura.flows -p 8080

# b) exporte a CA do mitmproxy (gerada em ~/.mitmproxy na 1a execução)
#    arquivo: ~/.mitmproxy/mitmproxy-ca-cert.cer

# c) faça o JRE do PJe Office confiar nessa CA (o Java tem truststore próprio,
#    não usa o do Windows). Rode um shell "como Administrador":
"C:\Program Files\PJeOffice Pro\jre\bin\keytool" -importcert -noprompt ^
  -alias mitmproxy -cacerts -storepass changeit ^
  -file "%USERPROFILE%\.mitmproxy\mitmproxy-ca-cert.cer"

# d) feche o PJe Office e relance apontando o proxy para o JVM:
#    edite o atalho/serviço para incluir as flags, ou rode o jar direto:
"C:\Program Files\PJeOffice Pro\jre\bin\java" ^
  -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=8080 ^
  -Dhttp.proxyHost=127.0.0.1  -Dhttp.proxyPort=8080 ^
  -jar "C:\Program Files\PJeOffice Pro\pjeoffice-pro.jar"

# e) faça UM login por certificado no PJe. No mitmproxy, ache o fluxo para
#    sso.cloud.pje.jus.br/.../pjeoffice-rest e leia método, headers e corpo.
```

Reverter depois: remova o alias do truststore
(`keytool -delete -alias mitmproxy -cacerts -storepass changeit`) e tire as flags de proxy.
Isso restaura o PJe Office ao estado original — a CA do mitmproxy é só sua e some do JRE.

> É interceptação do seu próprio tráfego, na sua máquina, com o seu certificado, para
> entender um protocolo com o qual você vai integrar. Não versione `captura.flows`.

**2. `--dry-run`.** `node 03-submit.mjs --dry-run` imprime exatamente o request que o kit
vai enviar (URL, headers, corpo, redigidos). Compare com o fluxo capturado em (1).

**3. Log do próprio PJe Office.** Um login por certificado real deixa em
`~/.pjeoffice-pro/pjeoffice-pro.log` os passos "Assinando o conteúdo" e "Enviando
assinatura para o servidor", além do GET de negociação de versão a `/pjeofficepro`.
Serve para confirmar endpoint/versão sem proxy.

Anote em `ACHADO-A.md`: URL final, método, Content-Type, nomes de campo, formato do
`certChain`, se manda header `versao`, e o corpo da resposta.

### Experimento B — replay out-of-band com o A3

```
node 01-capture-challenge.mjs        # GET página -> state.json (codigoSeguranca, mensagem, form, cookies)
pwsh -NoProfile -File 02-sign-mscapi.ps1   # assina via loja do Windows (MSCAPI, recomendado) -> state.json
node 03-submit.mjs                   # POST /pjeoffice-rest + submit do form -> veredito
```

Variante PKCS#11 (opcional): `node 02-sign-a3.mjs` assina direto pelo driver
`aetpkss1.dll`. Se der `Win32 error 126`, a DLL existe mas as dependências dela não estão
no PATH — adicione a pasta do SafeSign (`C:\Program Files\A.E.T. Europe B.V\...`) ao PATH,
ou use o assinador MSCAPI, que não tem esse problema.

**Sucesso** = o submit final retorna 302 para `…/login.seam?...&code=…` (ou pede OTP e, após
`PJE_OTP`, retorna o 302 com code). **Falha** = 4xx/HTML de erro no `/pjeoffice-rest` ou form
recusado. O `03-submit.mjs` imprime status e corpo (redigidos) de cada etapa.

Interpretação:
- **Aceitou** -> o transporte é desacoplado do PJe Office. Vá para C.
- **Recusou no `/pjeoffice-rest`** -> ajuste o contrato conforme o Experimento A.
- **Aceitou o POST mas recusou o form** -> a correlação uuid/cookie/sessão precisa de ajuste.

### Experimento C — trocar a fonte da assinatura por nuvem

`04-cloud-cert.mjs` é o ponto de troca: mesma `mensagem`, assinatura vinda de uma **API de
certificado em nuvem** (ex. BirdID ou NeoID) em vez do PKCS#11 local. Requer conta e
credenciais do provedor. Se B funcionou e C também, o produto pode ser **100% nuvem**.

## Arquivos

| arquivo | papel |
|---|---|
| `lib.mjs` | cookie jar, fetch, parser da página, montagem do payload, redação de logs |
| `01-capture-challenge.mjs` | captura desafio + form + cookies |
| `02-sign-mscapi.ps1` | assina via loja do Windows / MSCAPI (recomendado) |
| `02-sign-a3.mjs` | assina via PKCS#11 (A3), variante |
| `03-submit.mjs` | entrega assinatura + submete login; `--dry-run` só mostra os requests |
| `04-cloud-cert.mjs` | stub do assinador em nuvem (Experimento C) |
| `state.json` | estado entre etapas (gitignored — contém segredos) |

## Nota sobre `MD5withRSA`

O PJe assina a `mensagem` com `MD5withRSA` (confirmado no log). É legado, mas é o que o
servidor espera; o kit usa o mecanismo PKCS#11 `CKM_MD5_RSA_PKCS`. Não trocar para SHA256
sem confirmar que o servidor aceita.
