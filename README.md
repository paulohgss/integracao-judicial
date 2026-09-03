# Integração Judicial — PJe sem PJe Office

Pesquisa e ferramental para **autenticar e peticionar no PJe de forma programática**, sem
depender do assinador oficial (PJe Office / Shodô). Base técnica para automação de
peticionamento em produto jurídico.

## O que já está provado

- **Login por certificado digital funciona fora do PJe Office.** Validado ponta a ponta no
  PJe TRF5 1º grau: assinatura gerada localmente (A3 via MSCAPI/.NET), entregue por cliente
  HTTP comum, e o Keycloak fechou o login (302 com `code`).
- **Contrato do endpoint de autenticação** (`/pjeoffice-rest`, Quarkus): campos `uuid`,
  `mensagem`, `assinatura`, `certChain`.
- **Formato do `certChain`**: base64 de um CertPath **PkiPath** (SEQUENCE DER, da raiz para a
  folha). Descoberto lendo o código-fonte do `signer4j` (MIT), não por tentativa e erro.
- **Algoritmo**: o servidor **exige `MD5withRSA`**. SHA-256 é recusado.
- **Assinatura de documento** (`cnj.assinadorHash`): o PJe entrega o hash pronto (MD5) e uma
  `uploadUrl`; o assinador devolve a assinatura. O campo `arquivos[]` é uma lista — é assim que
  o botão "protocolar" assina todas as peças de uma vez.
- **Peticionamento (intermediária)**: upload multipart em `/pje/seam/resource/upload?cid=…`,
  classificação por postbacks JSF, e assinatura em lote.

Detalhes completos em [DESCOBERTA-login-certificado-pjeoffice.md](DESCOBERTA-login-certificado-pjeoffice.md).

## Veredito de engenharia

Os **primitivos de certificado** (login e assinatura) são limpos e reproduzíveis fora do PJe
Office. A **navegação do peticionamento**, porém, é JSF/Seam legado (`ViewState`, `cid`, ids
dinâmicos `j_id####`) — não há REST limpo de peticionamento no PJe 1G. Reproduzir a conversa
JSF por HTTP puro é frágil; é por isso que o mercado usa RPA/navegador.

**Arquitetura recomendada:** script determinístico no caminho feliz já mapeado + os primitivos
de certificado próprios, com LLM apenas para classificação de tipo documental e auto-recuperação
quando um passo falha, e **confirmação humana antes do protocolo final**.

## Estrutura

| caminho | conteúdo |
|---|---|
| `DESCOBERTA-login-certificado-pjeoffice.md` | mapa técnico completo dos fluxos |
| `experimento-sso-certificado/` | kit executável que valida o login out-of-band |

## Kit de experimento

```
cd experimento-sso-certificado
npm install                                # opcional (variante PKCS#11)
node 01-capture-challenge.mjs              # captura desafio + cookies
pwsh -NoProfile -File 02-sign-mscapi.ps1   # assina via loja do Windows (A3)
$env:PJE_CPF="<cpf>"; node 03-submit.mjs   # entrega assinatura + login
```

Ver [experimento-sso-certificado/README.md](experimento-sso-certificado/README.md).

## Segurança

- Este repositório é **privado** e não contém credenciais, certificados, HARs nem sessões.
- `state.json`, HARs e páginas capturadas ficam fora do versionamento (ver `.gitignore`).
- Todo o trabalho usa **certificado, login e conta do próprio titular**, para fins de
  interoperabilidade. Nada aqui acessa dados de terceiros.

## Estado

Pesquisa validada; automação de peticionamento ainda não implementada.
