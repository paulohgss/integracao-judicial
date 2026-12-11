# Petição inicial: o PDPJ (Portal de Serviços do Jus.br) comparado ao PJe TRF5 que automatizamos

Data: 11/12/2026. **Só leitura de documentação pública:** nada foi enviado ao PDPJ. Fontes:

- a página [Petição Inicial (Novo Processo)](https://docs.pdpj.jus.br/servicos-negociais/portal-servicos/pet-inicial/),
  atualizada em 07/10/2025. Ela avisa: "a funcionalidade está em desenvolvimento, logo, o payload/atributos ainda
  sofrerá algumas modificações";
- a especificação OpenAPI pública do Portal de Serviços, em homologação
  (`https://portalexterno-tribunais.stg.pdpj.jus.br/v3/api-docs/publico`, servida pelo
  [Swagger](https://portalexterno-tribunais.stg.pdpj.jus.br/swagger-ui.html)). A especificação completa pede token;
- as especificações públicas do Repositório de Binários (`gateway.stg.cloud.pje.jus.br/repositorio/v2/api-docs`) e
  das Tabelas Processuais Unificadas, a TPU (`gateway.stg.cloud.pje.jus.br/tpu/v2/api-docs`);
- consultas à TPU pública, para conferir os códigos usados no protocolo real de 11/12/2026.

O lado do PJe é o protocolo que fizemos ([DESCOBERTA-protocolo…](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md))
e o modelo do caso ([MODELO-DO-CASO.md](peticionamento/MODELO-DO-CASO.md)).

## 1. Resumo

O PDPJ tem uma **API de petição inicial**: dados estruturados por código, documentos pelo hash e um pedido só. É o
oposto do PJe TRF5, em que refazemos cerca de 110 requisições de tela.

| | PJe TRF5 1G (o que fizemos) | PDPJ, Portal de Serviços |
| --- | --- | --- |
| Situação | **funciona em produção** (11/12/2026) | **em desenvolvimento** (doc. de 10/2025); só vimos a homologação |
| Forma | telas JSF; o script imita o navegador | REST/JSON, documentada |
| Dados do processo | texto das listas ("CE / Fortaleza") | códigos inteiros (TPU e tabelas do tribunal) |
| Documentos | upload em cada tela, até 10 MB, MD5 conferido | enviados antes ao repositório do PDPJ e citados pelo **SHA-1** |
| Assinatura | cada documento assinado com o A3 (MD5withRSA) antes de protocolar | o pedido não tem campo de assinatura (ver 4.4) |
| Ensaio | o rascunho no PJe e o `--ensaio` | também há rascunho: `criarRascunho`, depois `protocolar` |
| Resultado | **na hora**: "Processo distribuído com o número X para o órgão Y" | **assíncrono**: o tribunal processa e devolve por callback; o cliente consulta |
| Id de cada documento nos autos | **sim**, na lista de assinatura | **não**: só o id do documento no Portal |
| Quem pode chamar | o advogado, com o login dele | rotas `/integracoes/{sistema}/…`: um "sistema de origem" com token Bearer. Não está claro se o token do advogado serve (ver 6) |
| Tribunais | só o TRF5 1G | qualquer tribunal que adote o serviço. A adesão do TRF5 não está confirmada |

**Conclusão:** hoje o PDPJ ainda não substitui o PJe TRF5. Ele está em desenvolvimento, a adesão do TRF5 e a
credencial do "sistema" não estão confirmadas, e ele não devolve os ids dos documentos nos autos. Mas é o caminho de
longo prazo, para vários tribunais e sem imitar telas. **O modelo de dados do iusprev-flow deve servir aos dois desde
já:** guardar os **códigos da TPU**, e não o texto das listas do PJe, e guardar também o **SHA-1** de cada arquivo
(seção 5).

## 2. O fluxo no PDPJ

1. **Enviar cada arquivo ao Repositório de Binários.**
   - `GET /repositorio/api/v1/arquivos/uploads/url?contentType=&hash=&jtr=` devolve uma URL do S3 para o upload.
   - `GET /arquivos/{hash}/existe` diz se o arquivo já está lá. O repositório é endereçado pelo conteúdo: o mesmo PDF
     não sobe duas vezes.
2. **Criar a petição**, por um destes dois caminhos:
   - `POST /api/v1/integracoes/{sistema}/peticoes-iniciais/rascunho` (`criarRascunho_1`) cria o rascunho e devolve
     201 com o `idPeticaoInicial`, sem protocolar. Depois, `POST …/peticoes-iniciais/{id}/protocolar` (`protocolar_2`)
     protocola o rascunho;
   - `POST /api/v1/integracoes/{sistema}/peticoes-iniciais/protocoladas` (`criarEProtocolar`) cria e protocola de uma
     vez.

   Nos dois, a resposta é `{ idPeticaoInicial, idProtocolo, numeroProcesso, numeroRecibo, status }`.
3. **O tribunal recebe** pelo serviço de notificações (evento `PeticaoInicialProtocolada`). Ele busca a remessa
   (`PeticaoInicialIntegracaoDTO`: os dados básicos, os polos e os documentos com `urlConteudo`, `hash`, `assinatura`
   e `cadeiaCertificado`), distribui e chama o **callback** `POST /api/v2/protocolos/{protocolo}/callback`. O callback
   leva `numeroProcesso`, `idOrgaoDistribuido`, `protocolo` (o do tribunal), `dataHora`, `sucesso` e `erros`.
4. **O cliente acompanha** por `GET /api/v1/integracoes/{sistema}/peticoes-iniciais/{id}` (`consultar`): o status, o
   número do processo e o recibo. O Portal junta sozinho o documento **"Recibo CNJ"** à petição.

O passo 2 em duas etapas permite manter o padrão de segurança que usamos no PJe: montar, conferir, pedir a
confirmação humana e só então protocolar.

## 3. Campo a campo

As colunas: o campo do nosso [modelo do caso](peticionamento/MODELO-DO-CASO.md), como ele vai ao PJe TRF5 e como vai
ao PDPJ (`CriarRascunhoPeticaoInicialIntegracaoRequestDTO`; `*` = obrigatório).

### 3.1 Dados do processo

| Nosso modelo | PJe TRF5 (texto da tela) | PDPJ | Observação |
| --- | --- | --- | --- |
| — | o advogado logado | `cpfPeticionante*`, `nomePeticionante*`, `oabPeticionante` | no PJe vem da sessão |
| — | o próprio PJe TRF5 1G | `jtrTribunal*` (int), `instancia*` | JTR do TRF5 a conferir |
| `area_direito` | "DIREITO PREVIDENCIÁRIO" | — | no PDPJ, só existe para filtrar classe e assunto |
| `jurisdicao` | "CE / Fortaleza" | `jurisdicao*` e `codigoLocalidade*` (int) | **os códigos do TRF5 não estão na API pública** (6) |
| — | escolhido pelo PJe | `competencia*` (int) | "obrigatório quando há potencial conflito de competência" |
| `classe` | "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)" | `classeProcessual*` = **436** | **o mesmo código da TPU**: o PJe o mostra entre parênteses |
| `assunto.codigo` | 11946, pela busca "BENEFICIO ASSISTENCIAL" | `assuntos*[{codigo: 11946, principal: true}]` | **o mesmo código da TPU** (3.4) |
| mais de um assunto (não cobrimos) | cada um pela busca; **o primeiro incluído virou o principal** (2ª captura, visto uma vez: 11946 e 6177 Concessão) | a lista `assuntos`, com `principal` explícito | no PJe, a ordem decide; no PDPJ, o campo |
| `prioridades` | "Pessoa com deficiência" | `prioridades[{prioridade: 'PESSOAS_DEFICIENCIA'}]` | enum (3.3) |
| `justica_gratuita` | rádio Sim/Não | `assistenciaJudiciaria` | também há por parte |
| `tutela_liminar` | rádio Sim/Não | `pedidoLiminar` | |
| `valor_causa` | "47.301,80" | `valorCausa*` (número) | |
| — (não cobrimos) | segredo de justiça: sim/não e um motivo em texto, que cita o CPC de 1973 ([2ª captura](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#segunda-captura-bpc-de-criança-com-representante-e-mpf-11122026)) | `nivelSigilo` (0 a 5) | 0 público; 1 segredo de justiça; 2 a 5, sigilos. O PDPJ não pede motivo |
| — | — | `processoVinculado` | prevenção e dependência |

### 3.2 Partes

| Nosso modelo | PJe TRF5 | PDPJ (`partes*[]`, `PartePeticaoInicialIntegracaoDTO`) |
| --- | --- | --- |
| `polo_ativo[].cpf` | pesquisa o CPF; **o nome vem da Receita** | `nomeParte*` (**o cliente informa o nome**), `tipoPolo*: 'AT'`, `tipoPessoa*: 'FISICA'`, `documentos*[{numeroDocumento, tipoDocumento: 'CMF', principal: true}]` (CMF = CPF) |
| `polo_ativo[].tipo_parte` "AUTOR" | lista "AUTOR" | na remessa ao tribunal, `tipoParte` "Requerente" |
| o advogado | entra sozinho (o logado) | `representantes[{nome, numeroDocumentoPrincipal (CPF), tipoRepresentante: 'A', inscricao: 'CE0000000'}]` **em cada parte** |
| — | endereço do cadastro do PJe | `enderecos[]` (CEP, logradouro, número, bairro, cidade, UF, país) |
| — | — | `sexo`, `dataNascimento`, `nomeMae`, `estadoCivil`, `profissao`, `email`, `telefone`… (opcionais) |
| **representante legal** (a mãe da criança) — não cobrimos | botão próprio no polo ativo: tipo (REPRESENTANTE, TUTOR, CURADOR…), CPF e a parte vinculada; aparece como "(REPRESENTANTE)" ([2ª captura](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#segunda-captura-bpc-de-criança-com-representante-e-mpf-11122026)) | não há campo claro. `representantes` é a representação **processual** (advogado, MP, defensoria). O mais próximo é `tipoRelacionamentoPessoal {pessoa, documento}` (6) |
| `polo_passivo[]` INSS, CNPJ 29.979.036/0001-40 | pesquisa de órgão público, conferida pelo CNPJ | `tipoPolo: 'PA'`, `tipoPessoa: 'JURIDICA'` (há também `'ORGAOREPRESENTACAO'` e `'AUTORIDADE'`), documento CNPJ. O exemplo oficial usa `'CMF'` também para CNPJ |
| `outros_participantes[]` MPF, "FISCAL DA LEI" | aba "Outros participantes" (2ª captura) | `tipoPolo: 'FL'` |
| `outros_participantes[]` CEAB-DJ, "ÓRGÃO DE CUMPRIMENTO" | aba "Outros participantes" | `tipoOutrosParticipantes` (texto livre, valores não documentados). Os polos documentados são AT, PA, TC (terceiro), FL (fiscal da lei), TJ, AD (amicus curiae) e VI (vítima). "Órgão de cumprimento" não aparece (6) |

### 3.3 Prioridades

| PJe TRF5 (lista da tela) | PDPJ (enum `prioridade`) |
| --- | --- |
| Pessoa com deficiência | `PESSOAS_DEFICIENCIA` |
| Pessoa idosa (60+) | `IDOSO` |
| Pessoa idosa (80+) | `IDOSO_MAIS_80` |
| Doença terminal | `DOENCA_TERMINAL` |
| Juízo 100% Digital | `JUIZO_DIGITAL` |
| Pessoa em situação de rua | `PESSOA_SITUACAO_RUA` |
| Ré(éu) presa(o) | `REU_PRESO` |
| **Pessoa com transtorno do espectro autista** | **não há**. Ficaria `PESSOAS_DEFICIENCIA` (Lei 12.764/2012, art. 1º, § 2º, a conferir no Planalto) |
| Quilombola | não há |
| — | `REU_HOSPITALIZADO`, `SAUDE` |

### 3.4 Os códigos da TPU, conferidos

Consultas à TPU pública da PDPJ em 11/12/2026:

| O que | Código | Nome na TPU | Uso |
| --- | --- | --- | --- |
| classe | **436** | Procedimento do Juizado Especial Cível | a classe do protocolo de 11/12/2026 |
| classe | 7 | Procedimento Comum Cível | o rito `vara` do iusprev-flow |
| assunto | 6114 | Benefício Assistencial (Art. 203,V CF/88) | o pai dos dois abaixo |
| assunto | **11946** | Pessoa com Deficiência | o BPC da pessoa com deficiência (o de 11/12/2026) |
| assunto | **11947** | Idoso | **o BPC ao idoso**: responde ao D3 da [proposta de integração](docs/proposta-integracao-iusprev-flow.md) |
| documento | 202 | Petição Inicial | o documento principal (a página do PDPJ cita "58 - Petição Inicial", mas na TPU o 58 é "Ato Impugnado": um erro da página) |
| documento | 99 | Instrumento de Procuração | |
| documento | 100 | Laudo | filhos: 312 Laudo de Exame, 315 Laudo (Outros)… |
| documento | 14505 | Processo Administrativo | |
| documento | 70 | Comprovante | |
| documento | 106 / 14403 | Outros Documentos / Documentos Diversos | |
| documento | — | "Documento de Identificação", "Documento Comprobatório" | **não existem na TPU nacional**: são tipos locais do PJe TRF5 |

### 3.5 Documentos

| Nosso modelo | PJe TRF5 | PDPJ (`documentos*[]`, `DocumentoDTO`) |
| --- | --- | --- |
| `peticao_inicial.arquivo` | upload no editor, modo PDF | `principal*: true` |
| `anexos[].arquivo` | upload na área de anexos | `principal*: false`, `ordem*` |
| `tipo` (texto do PJe) | lista local do TRF5 (129 tipos) | `idTipoDocumento*` ("de acordo com o cadastro do tribunal no Portal") e `nomeTipoDocumento*`. Na remessa ao tribunal, `tipoDocumento {codigo, descricao}` "conforme a TPU do CNJ". `GET /api/v1/tipo/documento/tribunal?tribunal=` lista os tipos do tribunal, e a documentação pede "não fixe tipos de documento no cliente" |
| `descricao` | campo de descrição | `descricao*` (até 255) e `nome*` (até 255) |
| — | sigilo do documento | `sigiloso*` (bool; na remessa, `nivelSigilo` de 0 a 5) |
| o PDF local | MD5 conferido contra a lista do PJe | `hash` **SHA-1** do arquivo já enviado ao repositório, `tamanho*`, `mimeType*` |
| limite de 10 MB | do PJe | não documentado |

## 4. As diferenças que importam

### 4.1 Os códigos, e não o texto

No PJe, o script escolhe pelo texto visível, sem acento e sem caixa. No PDPJ, tudo é código. **A classe e o assunto
já são os mesmos códigos da TPU nos dois:** o PJe só os mostra como texto. A jurisdição, a localidade, a competência
e o tipo de documento são **códigos de cada tribunal**, sem tabela pública.

**O que o PJe TRF5 posta são ids internos, e não os códigos da TPU.** Na gravação do protocolo (HAR):

| Combo | Valor postado | Texto da tela | Código na TPU |
| --- | --- | --- | --- |
| área do direito | 229 | DIREITO PREVIDENCIÁRIO | — |
| jurisdição | 5 | CE / Fortaleza | — |
| classe | 94 | PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436) | 436 |
| documento principal (`cbTD`) | 415 | Petição inicial | 202 |
| tipo do anexo (`tipoDoc`) | 380 | Instrumento de Procuração | 99 |
| tipo do anexo (`tipoDoc`) | 362 | Documento de Identificação | não existe |
| tipo do anexo (`tipoDoc`) | 360 | Documento Comprobatório | não existe |
| participação (`comboParticipacao`) | 312 / 313 | FISCAL DA LEI / ÓRGÃO DE CUMPRIMENTO | — (polo `FL` / sem equivalente) |
| tipo de representação (`comboRepresentacao`) | 299 a 304 | ADVOGADO, CURADOR, PROCURADOR, REPRESENTANTE, TESTEMUNHA, TUTOR | — |
| prioridade (`prioridadeProcesso`) | 316 a 324 | os itens de 3.3, em ordem alfabética do rótulo | enum `prioridade` |
| nacionalidade (`selectPaisNacionalidade`) | 50 / 181 | Brasil / Não informado | `enderecos[].pais` é outro campo |

Os ids das linhas de baixo vêm da segunda captura (criança com representante, sem protocolo); o 181 já vinha da
primeira.

O assunto não é postado pelo código. O PJe pesquisa pelo texto e escolhe a linha da grade de resultados. A grade
"Assuntos Associados" mostra o código TPU, a hierarquia ("DIREITO ASSISTENCIAL (12734) | Benefício Assistencial (Art.
203,V CF/88) (6114) | Pessoa com Deficiência (11946)"), um rádio "Assunto Principal" e "Complementar?". Na TPU, o
11946 fica sob "DIREITO ASSISTENCIAL", mesmo com a área "DIREITO PREVIDENCIÁRIO" escolhida no formulário.

Por isso o script escolhe pelo texto, e a tabela de cada tribunal precisa guardar o **texto** do PJe ao lado do
código da TPU. O id interno pode mudar.

### 4.2 O nome da parte

O PJe busca o nome na Receita pelo CPF, e o script confere com o nome esperado. O PDPJ recebe o nome do cliente
(`nomeParte*`). O cadastro do iusprev-flow passa a ser a fonte. Ele já tem o nome, conferido pela consulta de CPF da
proposta de reorganização do fluxo.

### 4.3 O resultado assíncrono

No PJe, o número sai na mesma resposta do botão Protocolar. No PDPJ, o pedido devolve o recibo, e o número vem
depois, quando o tribunal processa (status `ENVIADO_AO_TRIBUNAL`, depois `RESPONDIDO_OK` ou `RESPONDIDO_COM_ERRO`). O
callback traz o `idOrgaoDistribuido` (um id), e não o nome do órgão. Assim, o "resultado incerto" do script tem um
paralelo no PDPJ: protocolado no Portal, ainda sem a resposta do tribunal. O `resultado.json` da proposta precisa de
um estado a mais para isso (seção 5).

### 4.4 A assinatura

No PJe, cada documento é assinado com o A3 antes do protocolo. No PDPJ:

- o pedido do sistema **não tem campo de assinatura**;
- a remessa ao tribunal tem `assinatura` e `cadeiaCertificado` por documento, mas **vazios no exemplo oficial**.

Não está documentado se o Portal assina, se aceita o PDF assinado (PAdES) ou se dispensa a assinatura. É a principal
dúvida técnica (6).

### 4.5 Os ids dos documentos nos autos

O PJe devolve, na lista de assinatura, o id de cada documento, que o script casa ao arquivo pelo MD5. O PDPJ só dá o
id do documento **no Portal**, e o id nos autos fica com o tribunal. Pelo PDPJ, os ids voltariam ao caso pela consulta
do processo depois da distribuição, que é o caminho que a proposta dos documentos do iusprev-flow já prevê (4.4 de
lá). O casamento seria pelo **hash** se a consulta trouxer o SHA-1; se não, pelo tamanho e pelas folhas.

## 5. O que muda no modelo de dados proposto ao iusprev-flow

A [proposta de integração](docs/proposta-integracao-iusprev-flow.md) foi escrita para o PJe TRF5. Para servir também
ao PDPJ, sem refazer depois:

1. **Códigos da TPU, e não texto.** O `DadosNoPje` guarda a classe, o assunto e o tipo de documento **pelo código da
   TPU**, e o texto do PJe sai deles:

   | Campo | Código | Texto no PJe TRF5 |
   | --- | --- | --- |
   | classe | 436 | "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)" |
   | assunto | 11946 (deficiência) ou 11947 (idoso) | o texto de busca |
   | prioridades | o enum do PDPJ (`PESSOAS_DEFICIENCIA`, `IDOSO`, `IDOSO_MAIS_80`) | o texto da lista do PJe |
   | tipo de documento | TPU (99, 100, 14505, 202) | o nome local do TRF5 ("Documento de Identificação", "Documento Comprobatório"), numa tabela pequena por tribunal |

   **A TPU vem do `tipagem-juridica`.** Ele já é consumido pelo iusprev-flow, e outra sessão está trazendo a TPU para
   lá (11/12/2026). Nem o iusprev-flow nem este repositório criam catálogo próprio de classes, assuntos e tipos.
2. **O SHA-1 de cada arquivo.** É o endereço do arquivo no repositório do PDPJ. O WebCrypto do navegador o calcula,
   como o SHA-256. O `ArquivoDoPacote` e o `ArquivoEnviado` passam a guardar o `sha1`. O MD5 continua vindo do script,
   para o PJe.
3. **A jurisdição com dois nomes.** Fica o texto do PJe ("CE / Fortaleza") e, quando houver, os códigos do tribunal
   (`jurisdicao`, `codigoLocalidade`, `competencia`), numa tabela por tribunal **a descobrir** (6).
4. **A parte completa.** O PDPJ quer o nome, e aceita o endereço, o nascimento e a mãe. A ficha do iusprev-flow já os
   tem (`PessoaCadastrada`, com `endereco`). O pacote passa a levá-los. O PJe ignora o que não usa.
5. **O resultado com mais um estado.** `situacao` ganha `'enviado-ao-tribunal'`: protocolado no Portal, à espera do
   tribunal, com o `numeroRecibo`. O `ProtocoloDaPeca.noSistema` guarda `sistema: 'PJE' | 'PDPJ'`, o recibo e o
   `idOrgaoDistribuido`.
6. **O executor é trocável.** O pacote não muda. O que muda é quem o executa: o script do PJe TRF5 hoje; um cliente do
   PDPJ quando o tribunal aderir e a credencial existir. É a mesma ideia da fase 2 da proposta, com o iusPrev no lugar
   do script.

## 6. A conferir antes de usar o PDPJ

- [ ] **O TRF5 recebe petição inicial pelo PDPJ?** A funcionalidade estava em desenvolvimento em 10/2025, e o tribunal
  precisa assinar o evento `PeticaoInicialProtocolada` e implementar o callback.
- [ ] **A credencial.** As rotas são `/integracoes/{sistema}/…`, e `sistema` é o "identificador do sistema de origem".
  É preciso saber se exigem um sistema cadastrado no PDPJ (marketplace, client próprio) ou se o token do advogado
  serve. O token do advogado é o que o `pdpj-login` já obtém: client `portalexterno-frontend`, realm `pje`, o mesmo
  SSO do login por certificado deste repositório.
- [ ] **A assinatura dos documentos** (4.4).
- [ ] **Os códigos do TRF5:** o JTR, a `jurisdicao`, a `codigoLocalidade` e a `competencia` da Seção Judiciária do
  Ceará, e o `idTipoDocumento` de cada tipo (`GET /tipo/documento/tribunal?tribunal=TRF5`, que pede token; a
  documentação o descreve "para petição intercorrente").
- [ ] **O representante legal** da parte incapaz (3.2) e o **órgão de cumprimento** (`tipoOutrosParticipantes`). No PJe,
  os dois já estão mapeados (2ª captura). No PDPJ, falta achar o campo.
- [ ] **O endereço de produção** do Portal (só vimos `…stg…`) e as mudanças do payload desde 10/2025.

Para conferir sem risco, testar primeiro só as consultas com o token do advogado: `GET /tipo/documento/tribunal` e
`GET /peticoes-iniciais/{id}` com um id inexistente. Nunca testar `criarEProtocolar` em produção; em homologação, só
com dados fictícios.
