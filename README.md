# Integração Judicial — PJe sem PJe Office

Pesquisa e ferramental para **autenticar e peticionar no PJe de forma programática**, sem
depender do assinador oficial (PJe Office / Shodô). Base técnica para automação de
peticionamento em produto jurídico.

## O que já está provado

- **Protocolo de petição inicial ponta a ponta, sem navegador (11/12/2026).** No PJe TRF5 1º grau,
  pelo terminal: login, cadastro do processo, partes, upload de 22 PDFs, assinatura em lote com o
  A3 e protocolo, com a distribuição confirmada. Ver
  [DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md)
  e [peticionamento/](peticionamento/README.md).
- **Login sem CPF e sem senha:** só certificado + OTP, como o botão "CERTIFICADO DIGITAL". O fluxo
  precisa começar em `pje1g…/pje/login.seam`.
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

Detalhes completos em [DESCOBERTA-login-certificado-pjeoffice.md](DESCOBERTA-login-certificado-pjeoffice.md)
(login e assinatura) e [DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md)
(protocolo).

## Veredito de engenharia

Os **primitivos de certificado** (login e assinatura) são limpos e reproduzíveis fora do PJe
Office. A **navegação do peticionamento**, porém, é JSF/Seam legado (`ViewState`, `cid`, ids
dinâmicos `j_id####`) — não há REST limpo de peticionamento no PJe 1G. Reproduzir a conversa
JSF por HTTP puro é frágil; é por isso que o mercado usa RPA/navegador.

**Atualização (11/12/2026):** dá para reproduzir com segurança quando há (1) um cliente A4J que
serializa os forms exatamente como o navegador, (2) um teste de replay contra um HAR real e
(3) travas de conferência (MD5 de cada documento) antes de assinar. Foi assim que o protocolo
real deu certo. A fragilidade continua: uma mudança de tela no PJe exige um HAR novo e o replay.

**Arquitetura recomendada:** script determinístico no caminho feliz já mapeado + os primitivos
de certificado próprios, com LLM apenas para classificação de tipo documental e auto-recuperação
quando um passo falha, e **confirmação humana antes do protocolo final**.

## Estrutura

| caminho | conteúdo |
|---|---|
| `DESCOBERTA-login-certificado-pjeoffice.md` | mapa técnico completo dos fluxos |
| `DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md` | mapa do protocolo de inicial, armadilhas e travas |
| `experimento-sso-certificado/` | kit executável que valida o login out-of-band |
| `peticionamento/` | **script de protocolo de petição inicial** (ensaio, retomada de rascunho, assinatura, protocolo) |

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
  interoperabilidade.
- Dados de clientes usados nos protocolos (`peticionamento/casos/`) ficam fora do git.

## Estado

- Protocolo de **petição inicial** no PJe TRF5 1G: implementado e usado em produção
  (`peticionamento/`).
- Ainda não implementado: petição intermediária, outros tribunais e graus, e o MNI para
  protocolo.
