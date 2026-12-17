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

## Segunda captura: BPC de criança, com representante e MPF (11/12/2026)

Um rascunho foi montado à mão no navegador e gravado em HAR
(`pje1g-trf5-protocolo-pet-inicial/com-crianca-representada/`, fora do git). O rascunho foi criado de verdade
no PJe de produção (`incluiProcessoButton`) e deve ser **descartado no painel**, porque tem os dados reais das
partes. Era um BPC da pessoa com deficiência
para uma criança. **Não houve upload, assinatura nem protocolo**: a gravação para na aba de anexos. Ela cobre o que a
primeira captura não tinha:

- dois assuntos;
- parte menor de idade, com representante;
- um réu incluído e depois excluído;
- o MPF como fiscal da lei;
- a lista de prioridades;
- o segredo de justiça.

O script **ainda não faz** nada disso, salvo os vários assuntos (desde 17/12/2026). Esta seção é o mapa para os itens I2 e I3 da
[proposta de integração](docs/proposta-integracao-iusprev-flow.md#6-a-ordem).

### Mais de um assunto

- Cada assunto passa pela mesma pesquisa (`assuntoCompleto`) e pela escolha da linha na grade (`…:j_id397`,
  "Adicionar").
  - "BENEFICIO ASSISTENCIAL" devolveu 2 linhas: 11947 Idoso e 11946 Pessoa com Deficiência.
  - "CONCESSÃO" devolveu **14 linhas em 2 páginas**. A primeira foi 6177, "DIREITO PREVIDENCIÁRIO (195) | Pedidos
    Genéricos Relativos aos Benefícios em Espécie (6173) | Concessão (6177)". As outras 9 da primeira página eram, na
    maioria, de outras áreas, como pensão militar e serviço público; a segunda página não foi aberta.
  - Num termo genérico, a escolha pelo código é obrigatória, e o código pode estar fora da primeira página.
- **O primeiro assunto incluído virou o principal sozinho** (visto uma vez). Logo depois de incluído, o 11946 já
  estava marcado. Na grade "Assuntos Associados", o 6177 entrou depois e aparece em cima, sem a marca; o 11946
  continua principal. A marca é uma imagem: `radio-button_16x16.png` marcado, `radio-button-uncheck_16x16.png`
  não.
  - Trocar o principal é um link próprio na coluna "Assunto Principal" (`l_processoAssuntoListList:<linha>:…`, fila
    `processoPrincipalQueue`). A gravação não o usou.
  - Tudo indica que a ordem de inclusão decide o principal: o caso lista o principal primeiro, e o ensaio confere
    pela marca.

### Parte menor de idade

- A criança foi achada pelo CPF, como um adulto (`pesquisarDocumentoPrincipal`, `btnConfirmarCadastro`).
- **O "País de nascimento" (`selectPaisNacionalidade`) veio vazio** ("Selecione"). Ao clicar em "Salvar"
  (`btnComplementarDadosParte`), o PJe respondeu "campo obrigatório" nesse campo. Foi escolhido Brasil (`50`) e a
  parte entrou.
  - No protocolo real de um adulto, o campo veio preenchido com "Não informado" (`181`).
  - O script não clica em "Salvar": chama direto `btnInserirParteProcesso`. Espera-se que o PJe recuse com "campo
    obrigatório" e que o script pare, com o rascunho criado e sem a parte (não testado). Para cobrir a criança, ele
    precisa escolher Brasil quando o campo vier vazio.
- **Na grade do polo ativo, a criança aparece só pelas iniciais** ("A. B. C. - CPF: … (AUTOR)", com iniciais fictícias aqui). O
  representante e o adulto da primeira captura aparecem com o nome completo.
  - A conferência do script procura o CPF, e não o nome, na página: continua valendo.
  - Nenhuma conferência pode procurar o nome da criança na grade.

### O representante

É um botão próprio do polo ativo, ao lado de "vincular parte" (`formVincularPoloAtivo:supResetarVincRepPA`). O
`abrir_vinculacao` do script já o evita, de propósito. Abre um modal de três passos:

| passo | requisição | campos |
| --- | --- | --- |
| 1. Tipo | `formTipoRepresentacao:comboRepresentacao` | lista: ADVOGADO (299), CURADOR (300), PROCURADOR (301), **REPRESENTANTE (302)**, TESTEMUNHA (303), TUTOR (304). Na gravação, REPRESENTANTE |
| 2. Pré-cadastro | `preCadastroPessoaFisicaRepresentanteForm`: `pesquisarDocumentoPrincipal`, `btnConfirmarCadastro` | `tipoPessoa` F, `isBrasileiro` true, CPF. O nome vem da Receita, como na parte |
| 3. Dados | `formInserirRepresentanteProcesso`, abas "Partes Vinculadas", "Informações pessoais", "Documentos de identificação", "Endereços", "Meios de contato", "Outros nomes", "Outras filiações"; depois `btnInserirRepresentante` | nome, nome da mãe, sexo e nascimento, pré-preenchidos pelo PJe. Em "Partes vinculadas", `checkTipoRepresentacao` é uma caixa por parte do polo, **já marcada** para a parte |

- O value da caixa de "Partes vinculadas" (`305` na gravação) **não é** a lista do passo 1. Parece ser o id da parte
  neste processo, e provavelmente muda a cada processo (um HAR só). A caixa certa tem de ser achada pelo rótulo, que traz o nome e o papel
  ("… (AUTOR)").
  - Com a criança, o rótulo traz o nome completo (o da Receita), e não as iniciais da grade.
- Depois de inserido, o polo ativo lista três linhas: a criança (AUTOR), o advogado (ADVOGADO) e a representante
  (REPRESENTANTE).
- Não houve mensagem de sucesso. A conferência tem de ser o CPF do representante com "(REPRESENTANTE)" no polo
  ativo.

### O réu incluído e excluído

- O primeiro réu foi o INSS, pela pesquisa de órgão público. O segundo foi o CEAB-DJ INSS, também como réu: estava na
  página 2 da mesma busca "INSS".
- **A exclusão** é o botão da linha na grade (`gridPartesPoloPassivoList:<linha>:…`). O `onclick` começa por
  `if(!confirm('Esta ação removerá esse participante de todas as relações processuais neste polo. Confirma?')) return
  false;` e só então chama o `A4J.AJAX.Submit`, com `firstResult` e `page`.
  - O `confirm` é só do navegador: no postback, basta a chamada.
  - O índice da linha deve mudar quando outra parte sai, então a linha deve ser achada pelo CNPJ.
- Ficou só o INSS como réu.
- Serve ao script como **reparo**: se um ensaio puser uma parte errada, ela pode sair do rascunho sem descartá-lo.

### Outros participantes: CEAB-DJ e MPF

- A participação é a primeira escolha do modal (`formPasso1AssociarParticipante:comboParticipacao`): **FISCAL DA LEI
  (312)** ou **ÓRGÃO DE CUMPRIMENTO (313)**. Depois vêm a pesquisa de órgão público e `btnInserirOrgPub`, como no
  script de hoje.
- A pesquisa "MPF" devolveu **duas linhas parecidas**: "MINISTERIO PUBLICO FEDERAL - MPF" (03.636.198/0001-92) e
  "MINISTÉRIO PÚBLICO FEDERAL - MPF" (26.989.715/0011-84). Foi escolhida a primeira.
  - Este é o caso que justifica escolher a linha **pelo CNPJ**, e não pelo nome.
  - **Qual das duas é a correta para a SJCE não foi confirmado.** Confirmar com a secretaria ou num processo já
    distribuído antes de pôr no catálogo.
- Resultado final:

  | polo | parte | CNPJ |
  | --- | --- | --- |
  | réu | INSS | 29.979.036/0001-40 |
  | outros participantes | CEAB-DJ INSS (ÓRGÃO DE CUMPRIMENTO) | 29.979.036/0014-65 |
  | outros participantes | MPF (FISCAL DA LEI) | 03.636.198/0001-92 |

- A grade mostra o procurador de cada órgão: "Procuradoria Geral Federal (PGF/AGU)", "Procuradoria da CEAB-DJ INSS" e
  "Procuradoria da Republica (MPF)".
- O script de hoje deve cobrir isso, pela seleção por CNPJ: `outros_participantes` com
  `participacao: "FISCAL DA LEI"`. Não foi testado com o MPF. Pela D9 da proposta, ele entra na inicial com parte incapaz, pela primeira linha.

### Prioridades e segredo de justiça

- As prioridades têm ids internos de 316 a 324:

  | id | prioridade |
  | --- | --- |
  | 316 | Doença terminal |
  | 317 | Juízo 100% Digital |
  | 318 | Pessoa com deficiência |
  | 319 | Pessoa com transtorno do espectro autista |
  | 320 | Pessoa em situação de rua |
  | 321 | Pessoa idosa (60+) |
  | 322 | Pessoa idosa (80+) |
  | 323 | Quilombola |
  | 324 | Ré(éu) presa(o) |

  Na gravação, a lista só foi percorrida (`onchange`), sem gravar. O script já escolhe pelo texto.
- **Segredo de justiça** (`frmSegredoSig`, na aba de características):
  - O rádio `selectOneRadio` = `true` abre os motivos, também em rádio (`observacaoSegredo`):
    - "Lei 5.869/73 Art.155 I - Exigência do interesse público.";
    - "Lei 5.869/73 Art.155 II - Casamento, filiação, separação, divórcio, alimentos e guarda de menores.".
  - **Os dois textos citam o CPC de 1973**, e não o CPC de 2015 (art. 189). O valor postado é o próprio texto.
  - `grvSegredo` grava, e o PJe responde "Registro alterado com sucesso".
  - Na gravação, o segredo foi pedido, trocado de motivo e **desfeito** (`false` + `grvSegredo`): no rascunho, ele
    volta atrás.
- Justiça gratuita, tutela e valor da causa: os mesmos campos da primeira captura.

### Procedimento Comum: o passo "Tipo da Parte" (17/12/2026)

Visto no primeiro protocolo real do Procedimento Comum Cível (7), uma aposentadoria por tempo de contribuição:

- O modal de inclusão da parte começa por uma lista, "Tipo da Parte".
  - No JEF ela vem marcada e o pré-cadastro já está na tela.
  - No Comum ela vem em "Selecione", e o pré-cadastro **só aparece depois da escolha**.
- Opções no polo ativo: AUTOR, TERCEIRO INTERESSADO, ESPÓLIO, INVENTARIANTE. No passivo: REU e as mesmas três.
- O script escolhe o tipo só quando ele ainda não está marcado (`escolher_tipo_da_parte`).
- **O "País de nascimento" vazio não impede a inclusão** por `btnInserirParteProcesso`: um adulto entrou com ele em
  "Selecione". O "campo obrigatório" da criança veio do botão "Salvar" (`btnComplementarDadosParte`), que o script não
  usa.
- Dois assuntos (6118 principal e 6177) foram incluídos e conferidos em produção.

### O que o script precisa para cobrir este caso

1. **Vários assuntos** (I2; **feito em 17/12/2026**, só com a primeira página da busca), na ordem do caso, com o principal primeiro e a escolha pelo código, passando pelas páginas.
   A conferência é a marca na linha do código principal.
2. **País de nascimento vazio** (I2): escolher Brasil quando a lista vier em "Selecione".
3. **O representante** (I2), com a conferência pelo CPF.
4. **O segredo de justiça** (I3), com o motivo pelo texto da tela, e só quando o caso o pedir.
5. **O teste de replay**, contra este HAR, **até a aba de anexos**. O protocolo de um caso assim só é validado
   num protocolo real.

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
- Parte autora ainda sem cadastro no PJe: talvez o PJe peça endereço. Ainda não aconteceu. Na criança da segunda
  captura, o PJe pediu o **país de nascimento** (ver "Parte menor de idade").
- Endereçamento × competência: a competência que o PJe atribui (lida no resumo) pode não ser a do
  cabeçalho da inicial. Conferir no ensaio.
- Representante e segredo de justiça: mapeados na segunda captura, ainda não implementados. Vários assuntos:
  implementado (`assuntos` no caso) e usado em produção em 17/12/2026.
- Qual dos dois "MINISTÉRIO PÚBLICO FEDERAL - MPF" do PJe é o da SJCE. Até lá, vai o primeiro (D9 da proposta).
- O replay só cobre o que o HAR tem. O reparo do modo Editor e o envio das assinaturas foram
  validados apenas em produção.
