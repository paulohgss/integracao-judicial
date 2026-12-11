# Protocolo de petição inicial no PJe 1G TRF5 por HTTP (sem navegador, sem PJe Office)

> **Situação (11/12/2026):** funcionando em produção. O primeiro protocolo real foi uma inicial
> de BPC/LOAS, com 1 petição e 21 anexos, distribuída a uma vara do JEF Fortaleza. Login, montagem
> do processo, assinatura dos 22 documentos e protocolo foram feitos pelo terminal, com o
> certificado A3 e o código OTP. O código está em [`peticionamento/`](peticionamento/README.md).
> Os dados do cliente ficam em `peticionamento/casos/`, fora do git.

## Como chegamos aqui

1. **Captura.** Um protocolo real feito no navegador foi gravado em HAR
   (`pje1g-trf5-protocolo-pet-inicial/*.har`, fora do git): 327 requisições, do
   `cadastrar.seam` até "Processo distribuído com o número …".
2. **Mapa.** Para cada passo, listamos a requisição, os campos e a resposta. O que o PJe
   Office faz fora do navegador foi tirado do bytecode do `pjeoffice-pro.jar` (classes
   `PjeWebClient`, `PjeHashSigningTask`, `TarefaAssinadorHashReader`).
3. **Cliente A4J próprio** (`peticionamento/a4j.py`). Ele lê a página, descobre as chamadas
   `A4J.AJAX.Submit` e as jsFunctions, monta o postback como o navegador e aplica as respostas
   parciais.
4. **Teste de replay** (`peticionamento/teste_replay_har.py`). O roteiro roda contra o HAR,
   sem rede, e cada requisição é comparada campo a campo com a do navegador. Resultado: 110
   requisições iguais, do início ao protocolo. A única diferença é de ordem assíncrona do
   navegador.
5. **Ensaio real** (`--ensaio`). O script monta o rascunho completo e para antes de assinar.
6. **Protocolo real** (`--continuar <idProcesso>`). O script retoma o rascunho do ensaio,
   confere os documentos, pede confirmação humana e só então assina e protocola.

## Fluxo (o que o script faz)

| etapa | requisições (PJe 1G TRF5) |
|---|---|
| Login | `GET /pje/login.seam` → SSO; o desafio é assinado com o A3 (MD5withRSA); `POST /pjeoffice-rest`; form do Keycloak com **usuário e senha vazios** + `pjeoffice-code`; OTP; volta ao `login.seam` com `code` |
| Dados iniciais | `cadastrar.seam?newInstance=true`; `onchange` de área, jurisdição e classe (escolhidas pelo **texto**, porque os values são índices); `incluiProcessoButton` → redirect para `update.seam?idProcesso=N` |
| Assunto | pesquisa `assuntoCompleto` e escolha da linha pelo código (ex. 11946) |
| Partes | polo ativo por CPF (`pesquisarDocumentoPrincipal`, `btnConfirmarCadastro`, `btnInserirParteProcesso`); INSS e CEAB-DJ por busca de órgão público (com paginação do *inputslider*); participação "ÓRGÃO DE CUMPRIMENTO" |
| Características | justiça gratuita, tutela, valor da causa, prioridade |
| Petição principal | richfaces fileUpload multipart em `update.seam?_richfaces_upload_uid=…`; chamada `onuploadcomplete`; jsFunction `gravarDocumentoPdf` |
| Anexos | jsFunction `acaoAjaxAdicionarProcessoDocumento(jsonProcessoDocumento)`; para cada linha: `onchange` do tipo, upload Dropzone em `/pje/seam/resource/upload?cid=…`, `commandLinkAtualizarComboTipoDocumento`, `commandLinkGravar` |
| Conferência | lista `getUrlAssinaturas()` (id, codIni, **md5**, isBin): o MD5 de cada documento no PJe é comparado com o do PDF local |
| Assinatura | jsFunction `prepararParaAssinar` (data `sucesso`); para cada documento, `RSA.SignHash(md5, MD5, PKCS#1)`; `POST /pje/arquivoAssinadoUpload.seam?action=processoUpdateAction&cid=…&mo=P` com `assinatura`, `cadeiaCertificado` (PkiPath b64), `id`, `codIni`, `hash`, `isBin`; jsFunction `concluirPadrao` |
| Protocolo | aba `informativo`, `formBotoesAcao:btnProtocolar`; a resposta traz "Processo distribuído com o número X para o órgão Y." |

O formato do envio da assinatura, deduzido do bytecode do PJe Office (que faz esse POST fora do
navegador, por isso ele não aparece no HAR), foi **confirmado em produção**: os 22 documentos
foram aceitos.

## O que aprendemos (e não estava óbvio)

### Login
- **Não precisa de CPF nem de senha.** Nas capturas antigas o form ia com CPF e senha, mas eles
  vinham do preenchimento automático do navegador. Com `username`/`password` vazios e o
  `pjeoffice-code`, o SSO aceita e pede só o OTP. TRF5 1G = **certificado + OTP**.
- **O login tem de começar em `pje1g…/pje/login.seam`.** É o PJe que cria a sessão
  (`JSESSIONID`, `OAuth_Token_Request_State`) e gera o `state`. Indo direto ao SSO com um
  `state` próprio, o SSO devolve o `code`, mas o PJe não abre a sessão.

### Serialização igual à do navegador (achados do replay)
- **Forms aninhados.** O A4J insere as respostas por `outerHTML`, ou seja, pelo parser HTML5.
  Um `<form>` aberto dentro de outro é ignorado, e o `</form>` dele "fecha" o externo: os campos
  depois disso ficam fora do form. Isso decide quais campos vão em cada postback. O
  `_anotar_forms` reproduz essa regra no momento do parse, usando o form do ponto de inserção
  como contexto.
- **`A4J.Query.appendParameter`** guarda os campos num objeto por nome. Um nome repetido vira
  lista, mas um valor anterior vazio (`""`) é sobrescrito (por isso o `autoScroll` sai uma vez só).
- O `_link_hidden_` e o `j_idcl` do próprio form não são enviados (o script de limpeza da página
  os remove).
- O **Dropzone** mostra o nome do arquivo com espaços normalizados, mas o upload envia o nome
  original.
- Os ids `j_id####` não são fixos no código: as chamadas são localizadas pelo trigger, pelo dono
  e evento, pelo nome da jsFunction ou pelo contexto (ex. `onuploadcomplete`).

### Rascunho reaberto: a armadilha do modo Editor
- Ao reabrir um rascunho (`update.seam?idProcesso=N&tab=assunto…`), a aba de documentos vem com
  **"Editor" (HTML) marcado** em vez de "PDF".
- Funções da aba como `carregaProtocolarDocumentoBean` e `prepararParaAssinar` enviam o
  formulário inteiro. Se forem chamadas nesse estado, o PJe **troca a petição em PDF por um texto
  vazio do editor**, mantendo o mesmo id e com os anexos ligados a ela. Isso aconteceu uma vez e
  a conferência de MD5 barrou antes da assinatura.
- Correção: depois de abrir a aba, o **primeiro envio é só a troca do rádio para PDF**. Depois o
  script lista os documentos, reenvia o PDF se a principal não bater, e assina **sem sair da aba**.
  O resumo (aba Protocolar) é lido **antes** de preparar a assinatura.
- Num rascunho reaberto, a lista `getUrlAssinaturas()` só aparece depois de `prepararParaAssinar`,
  que não assina nada. Depois dos uploads, ela já vem na página.

## Travas de segurança no script

1. `--ensaio` monta o rascunho e para. Sem ele, só assina e protocola depois que a pessoa
   digita `PROTOCOLAR`.
2. Antes de pedir a confirmação, o MD5 de cada documento no PJe é comparado com o PDF local.
   Precisa haver exatamente os mesmos documentos, sem nenhum a mais ou a menos.
3. Logo antes de assinar, há uma nova checagem: a principal tem de estar em modo PDF e a lista
   a assinar tem de ser **idêntica** aos PDFs do caso.
4. A primeira posição da lista tem de ser o PDF da `peticao_inicial`. PDFs com o mesmo conteúdo
   são recusados quando o caso é carregado, porque a conferência por MD5 não os distinguiria.
5. Cada envio de assinatura é recusado se vier com redirecionamento, página de login ou texto de
   erro. A resposta do PJe vai para o log.
6. Depois do `concluirPadrao`, só protocola se a área de documentos foi re-renderizada (sinal
   positivo de que o PJe processou a conclusão) e não lista nenhum documento pendente.
7. A confirmação por arquivo exige `PROTOCOLAR <idProcesso>` gravado depois da pergunta.
8. O relatório de falha descreve o estado real do processo:
   - antes de assinar: o rascunho está intacto;
   - no meio da assinatura: quantos documentos já foram assinados;
   - depois do botão Protocolar (inclusive com Ctrl+C): **resultado incerto**, saída 3, conferir
     no PJe antes de repetir.
9. O caso é validado contra o [modelo](peticionamento/MODELO-DO-CASO.md) antes de acessar o PJe.
10. Cliente A4J: uma resposta malformada, uma chamada ambígua ou um oncomplete condicional não
    são "adivinhados". O script para ou avisa no log, em vez de agir no elemento errado.

## MNI (webservice)

`https://pje1g.trf5.jus.br/pje/intercomunicacao?wsdl` responde e aceita o login do advogado
(até agora usado só para consulta). Não foi usado para o protocolo porque **não tem etapa de
rascunho**: a chamada `entregarManifestacaoProcessual` já protocola, então não permite ensaio
nem conferência antes. Pode valer para petições intermediárias, testando primeiro com
`consultarProcesso`.

## Pendências e ideias

- Tipos de documento mais específicos ("Laudo Médico", "Processo Administrativo") em vez de
  "Documento Comprobatório", conforme a preferência do escritório.
- Parte autora ainda sem cadastro no PJe: talvez o PJe peça endereço. Ainda não aconteceu.
- Endereçamento × competência: a competência que o PJe atribui (lida no resumo) pode não ser a do
  cabeçalho da inicial. Conferir no ensaio.
- O replay só cobre o que o HAR tem. O reparo do modo Editor e o envio das assinaturas foram
  validados apenas em produção.
