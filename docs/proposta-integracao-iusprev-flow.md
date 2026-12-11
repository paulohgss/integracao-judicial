# Proposta: o protocolo da petição inicial no PJe a partir do iusprev-flow

Data: 11/12/2026. Situação: proposta, para o usuário decidir (seção 7). **Esta proposta não muda código.** Ela diz o que
o iusprev-flow precisa guardar para que a petição inicial que ele gera seja protocolada no PJe pelo script deste
repositório (`peticionamento/`). Também diz o que volta do protocolo para o caso.

Foram lidos:

- **este repositório:** `peticionamento/` e o [MODELO-DO-CASO.md](../peticionamento/MODELO-DO-CASO.md), com o protocolo
  real de 11/12/2026 no PJe TRF5 1º grau;
- **o iusprev-flow:**
  - na `main`: as PRs 156 (a proposta `docs/proposta-documentos-do-caso.md`) e 166 (o corte que falha na exportação);
  - no branch `competencia-jfce`: a PR 170 (decisão 57, `competenciaJfce.ts`);
  - os tipos de `src/peticao/motor/tipos.ts` e `src/app/ficha/`;
  - `docs/triagem-bpc.md`;
- **o protótipo `inventario-documentos`:** `index.html` e `docs/modelo-de-dados.md`;
- **o iusPrev desktop:** `app.py`, `gerid.py`, `transporte.py`, `build.ps1`, `docs/PLANO_SEPARACAO_MOTOR.md`,
  `docs/PLANO_INTEGRACAO_DADOS.md` e `docs/PLANO_REQUERIMENTO_INSS.md`.

**Ver também** a [comparação com o PDPJ](../DESCOBERTA-peticao-inicial-pdpj-x-pje-trf5.md) (11/12/2026). O PDPJ
tem uma API de petição inicial, ainda em desenvolvimento, que recebe **códigos da TPU** e o **SHA-1** de cada arquivo.
A seção 5 de lá ajusta este modelo para servir aos dois: códigos da TPU vindos do `tipagem-juridica`, o `sha1` nos
arquivos e um estado a mais no resultado.

## 1. Resumo

O iusprev-flow já sabe quase tudo o que o PJe pede para distribuir uma inicial de BPC:

- o CPF da parte e o representante;
- o município, que dá a subseção (decisão 57);
- o rito, que dá a classe;
- a tutela, a gratuidade e a prioridade;
- o valor da causa;
- os anexos numerados e cortados, um tipo por arquivo (PR 157).

Falta pouco, e é isto:

1. **Os nomes do PJe.** O PJe não aceita "BPC_PESSOA_DEFICIENCIA" nem `LAUDO_MEDICO_ASSISTENTE`. Ele aceita o texto das
   listas dele: a área do direito, a jurisdição, a classe, o assunto, o tipo de documento e o órgão do polo passivo com o
   CNPJ. Hoje o réu só existe no texto da peça (`bpc-loas/montagem.ts:38`).
2. **O PDF da petição.** O app só gera .docx. O PJe recebe PDF, e o script confere o MD5 do arquivo exato que enviou.
3. **Um pacote para levar à máquina do advogado.** O certificado A3 não roda numa página web, e um script não lê o
   IndexedDB. O pacote é um .zip com o manifesto e os PDFs.
4. **Onde guardar o que volta:**
   - o número do processo;
   - o órgão julgador;
   - o id interno do PJe;
   - o id de cada documento nos autos.

   A proposta dos documentos (4.4) já prevê o `ArquivoEnviado` com o `idNosAutos`. Faltam alguns campos.

O ganho maior está no item 4. A proposta dos documentos espera os ids digitados à mão ou sugeridos pelo PDPJ, casando
por tamanho, nome e ordem. **O script de protocolo recebe do próprio PJe o id de cada documento**, na lista de assinatura,
junto com o MD5. Ele pode devolver esses ids sem casamento nenhum.

O protocolo real de 11/12/2026 também responde a parte do item em aberto da proposta dos documentos (seção 7, "se o PJe
guarda os mesmos bytes"): antes de assinar, o MD5 de cada um dos 22 PDFs no PJe era igual ao do arquivo local.

## 2. O que cada projeto tem hoje

| Conceito | `integracao-judicial` (script) | iusprev-flow | `inventario-documentos` | iusPrev desktop |
| --- | --- | --- | --- | --- |
| Entrada do protocolo | `casos/<caso>.json` com os textos do PJe ([modelo](../peticionamento/MODELO-DO-CASO.md)) | respostas da peça e ficha, no IndexedDB | estado no localStorage | — |
| Parte autora | CPF; o nome é conferido com o que o PJe traz da Receita | `PessoaFisica.cpf` e `cpf` nas respostas | `parteNome` | pasta `casos/<cpf>/` |
| Representante | **não cobre** | `repNome`, `repCpf`, `repQualidade` | — | — |
| Réu | órgão e CNPJ (INSS 29.979.036/0001-40) | só no texto da peça | — | — |
| Órgão de cumprimento | CEAB-DJ INSS (29.979.036/0014-65) | — | — | — |
| Jurisdição | "CE / Fortaleza" | `foroNoCeara(...).subsecao` (decisão 57, branch) | — | — |
| Classe | "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)" | `rito`: `jef`, `vara`, `delegada` | — | — |
| Assunto e área | texto e código CNJ | só `beneficioPretendido` | `beneficio` | — |
| Prioridade | lista do PJe | `FundamentoPrioridade`: `idoso80`, `idoso`, `deficiencia` | — | — |
| Valor da causa | texto "47.301,80" | número (`valorDaCausa`) | — | — |
| Petição | PDF | só .docx (`gerarDocumento`) | — | — |
| Anexos | PDF, tipo do PJe, descrição, até 10 MB | arquivos cortados no .zip (`montarPacote`), um tipo por arquivo, até 25 MB | nome do PDF e folhas | — |
| Integridade | MD5 de cada PDF contra o PJe | — | — | — |
| Depois do protocolo | número, órgão julgador e ids, só no log | `ProtocoloDaPeca` (data, número); `ArquivoEnviado` só proposto | `protocolo` e id por anexo, digitados | — |
| Certificado A3, OTP, confirmação | PowerShell 7 e janelas tkinter | não pode (navegador) | — | `gerid.py` (PowerShell 5.1, curl e Schannel), telas pywebview, `iusprev://` |

## 3. Onde cada parte roda

**Problema.** O protocolo exige três coisas na máquina do advogado:

- o certificado A3 da loja do Windows;
- o OTP;
- a confirmação "PROTOCOLAR" digitada por ele.

O iusprev-flow roda no navegador e guarda tudo no IndexedDB. O servidor dele (`server/worker.ts`) não tem login nem
banco, e não deve ter o certificado (`docs/plano-login-e-servidor.md`).

**Proposta.** O protocolo é feito em três passos, e só o do meio toca o PJe:

```
iusprev-flow (navegador)            máquina do advogado                       iusprev-flow
────────────────────────            ───────────────────────────────           ─────────────────────────
"Exportar para o PJe"   ──.zip──▶   protocolo (script; depois, iusPrev)  ──▶   "Registrar o protocolo"
 pacote.json + PDFs                  ensaio → confirmação → protocolo           lê resultado.json
                                     grava resultado.json                       (o advogado confere)
```

- **Agora (fase 1):** o script deste repositório lê o pacote (`--pacote`) e grava o `resultado.json` ao lado dele. Não
  depende de nenhuma mudança no iusPrev.
- **Depois (fase 2):** o protocolo passa a ser uma função do conector local do iusPrev. O
  `PLANO_SEPARACAO_MOTOR.md` (decisão 4, §5.1) já diz que o certificado A3, o curl e o `iusprev://` "não rodam numa
  página". O botão do iusprev-flow abre `iusprev://protocolar?...`, e as janelas do script viram telas do iusPrev:
  - o OTP, no molde de `login_certificado_*`;
  - a confirmação, no molde do passo 6 do `PLANO_REQUERIMENTO_INSS.md`.

  A seção 6 diz o que isso exige do build.

O **formato do pacote e do resultado é o mesmo nas duas fases**. O que o iusprev-flow guarda não muda quando o
executor mudar.

**O que não muda em fase nenhuma:**

- a confirmação é humana, local e por protocolo;
- o pacote **não autoriza** nada: ele descreve o que protocolar;
- o `--ensaio` continua sendo o primeiro passo.

## 4. O modelo de dados

### 4.1 Os dados do processo no PJe

**Problema.** O PJe distribui pelo texto das listas dele. O que o iusprev-flow sabe precisa virar esse texto, e o
advogado precisa ver o resultado antes de exportar.

**Proposta.** Uma função pura da inicial, `dadosNoPje(respostas, ficha, hoje)`, devolve:

```ts
// peticao/protocolo/pje.ts (novo)
/** O que o PJe pede para distribuir a inicial, nos textos das listas dele. */
export interface DadosNoPje {
  sistema: 'PJE';
  tribunal: 'TRF5';
  grau: 1;
  /** "DIREITO PREVIDENCIÁRIO" (decisão D3 da seção 7). */
  areaDoDireito: string;
  /** "CE / Fortaleza": `CE / ${foroNoCeara(cidade, uf, hoje).subsecao}`. */
  jurisdicao: string;
  /** "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)", pelo rito (ritoDe/comJuizo, nunca r.rito). */
  classe: string;
  /** Os assuntos, o principal primeiro: no PJe, o primeiro incluído virou o principal (visto uma vez). O texto da busca e o código CNJ. */
  assuntos: { busca: string; codigo: number }[];
  justicaGratuita: boolean;
  tutelaLiminar: boolean;
  /** No formato do PJe: "47.301,80". */
  valorDaCausa: string;
  /** Os textos da lista do PJe: "Pessoa com deficiência". */
  prioridades: string[];
  /** Segredo de justiça, com o motivo pelo texto da tela (o PJe o exige). Ausente = público: a exportação omite a chave,
   *  porque o script recusa qualquer chave que não executa, até `false`. Enquanto o I3 não existir, a exportação recusa. */
  segredoDeJustica?: { motivo: string };
}
```

Com o que o app já tem:

| Campo | De onde vem | O que falta |
| --- | --- | --- |
| `jurisdicao` | `foroNoCeara(cidade, uf, hoje)` (decisão 57). As 10 subseções têm exatamente os nomes da lista do PJe | Fora do Ceará, não há tabela: a exportação recusa |
| `classe` | `jef` dá "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)"; `vara` dá "PROCEDIMENTO COMUM CÍVEL (7)" | `delegada` é a Justiça Estadual, fora do PJe TRF5: a exportação recusa |
| `areaDoDireito`, `assuntos` | `beneficioPretendido` | A tabela `ASSUNTO_NO_PJE` (D3) |
| `justicaGratuita` | Tese T01 (fixa na inicial) | — |
| `tutelaLiminar` | Campo `tutela` (T18) | — |
| `valorDaCausa` | `valorDaCausa(r, hoje).valorCausa` ou `valorCausaManual` | Formatar com 2 casas |
| `prioridades` | `idoso80` dá "Pessoa idosa (80+)"; `idoso` dá "Pessoa idosa (60+)"; `deficiencia` dá "Pessoa com deficiência" | "Pessoa com transtorno do espectro autista" não tem fundamento no app (D5) |
| `segredoDeJustica` | Campo `sigilo` | O motivo (os dois textos da tela citam o CPC de 1973). O script não cobre (seção 6, I3) |

**A data.** A competência da decisão 57 muda em 1º/1/2027. A `jurisdicao` é calculada **no dia da exportação**, e não
no da geração do .docx. Se as duas datas derem subseções diferentes (`mudancaDeSubsecao`), a exportação avisa que o
endereçamento da peça e a jurisdição do PJe não batem.

**Na revisão.** O quadro "No PJe" mostra os dados acima, como o PJe os verá. É o mesmo resumo que o script exibe antes
de pedir "PROTOCOLAR".

### 4.2 As partes

**Problema.**

- O réu só existe no texto da peça.
- O órgão de cumprimento não existe no app.
- O representante existe no app, mas o script não o cobre. No BPC de criança, sempre há representante.

**Proposta.**

```ts
/** Um órgão público como o PJe o acha: pela busca, e conferido pelo CNPJ que ele exibe. */
export interface OrgaoNoPje { nome: string; cnpj: string; busca: string }

export const ORGAOS_NO_PJE = {
  INSS: { nome: 'INSTITUTO NACIONAL DO SEGURO SOCIAL - INSS', cnpj: '29.979.036/0001-40', busca: 'INSS' },
  CEAB_DJ_INSS: { nome: 'CEAB-DJ INSS', cnpj: '29.979.036/0014-65', busca: 'INSS' },
  /** D9: a primeira das duas linhas "MPF" do PJe, até eventual mudança. */
  MPF: { nome: 'MINISTERIO PUBLICO FEDERAL - MPF', cnpj: '03.636.198/0001-92', busca: 'MPF' },
} as const satisfies Record<string, OrgaoNoPje>;

export interface PartesNoPje {
  /** A parte autora. O nome é o da ficha: o script compara com o que o PJe traz da Receita e para se diferir. */
  autor: {
    cpf: string; nome: string; tipoDeParte: 'AUTOR';
    /** O "País de nascimento" do PJe, usado só se vier vazio (aconteceu com uma criança). Padrão: Brasil. Exige o I2. */
    nacionalidade?: string;
    /** Quem representa a parte (a mãe, o tutor, o curador). O tipo é o texto do PJe. Exige o I2 da seção 6. */
    representante?: { cpf: string; nome: string; tipo: 'REPRESENTANTE' | 'TUTOR' | 'CURADOR' };
  };
  polosPassivo: OrgaoNoPje[];                      // [INSS]
  outrosParticipantes: (OrgaoNoPje & { participacao: 'ÓRGÃO DE CUMPRIMENTO' | 'FISCAL DA LEI' })[];
}
```

- **O réu da inicial de BPC** é sempre o INSS, e o CEAB-DJ vai como órgão de cumprimento, como no protocolo de
  11/12/2026. Isso fica no catálogo, com uma regra pequena: a peça declara as partes que pede (`Peca.partesNoPje`).
- **O nome da parte** vai no pacote de propósito. Um CPF digitado errado traz outro nome da Receita, e o script para
  antes de criar a parte.
- **O MPF como fiscal da lei**: o PJe o aceita em "Outros participantes" (2ª captura). A busca "MPF" traz duas linhas
  parecidas, e só o CNPJ distingue. **Decisão D9:** ele entra na inicial com parte incapaz, como "FISCAL DA LEI", pela
  primeira linha (03.636.198/0001-92), até eventual mudança.
- **No tipagem-juridica** (resposta da sessão de lá, 11/12/2026):
  - o representante legal já existe como relação entre pessoas: `RepresentacaoLegal`, ADR 0025, espécies
    PODER_FAMILIAR, TUTELA, CURATELA e GUARDA;
  - o `ProcessoJudicial` ainda não tem parte, polo nem participação (ADR 0022, "a fazer"), então o fiscal da lei e o
    órgão de cumprimento não têm onde morar;
  - a lacuna é **a participação no processo**, com o representante apontando para a `RepresentacaoLegal`. O
    `representante` acima é o formato do pacote até lá;
  - o "tipo de representação" do PJe mistura representação processual e legal: a conversão proposta (PODER_FAMILIAR e GUARDA →
    REPRESENTANTE, TUTELA → TUTOR, CURATELA → CURADOR) fica do nosso lado, como a dos ids do PJe.

### 4.3 Os documentos

**Problema.**

- O PJe pede, para cada arquivo, um **tipo da lista dele** e uma descrição. O `TipoDocumental` da base é mais fino e
  não corresponde a esses tipos.
- O limite do PJe é **10 MB** por arquivo. O app aceita até 25 MB (`TAMANHO_MAXIMO`, `arquivos.ts:15`).
- A petição não tem PDF.

**Proposta.**

1. **A tabela de tipos,** como dado, com o padrão "Documento Comprobatório" para o que não está nela:

   Na comparação com o PDPJ, a tabela passa a guardar o **código da TPU** (99, 100, 14505…) e o nome local do PJe
   TRF5 ao lado.

   | `TipoDocumental` | Tipo no PJe (lista dos anexos) |
   | --- | --- |
   | `PROCURACAO` | Instrumento de Procuração |
   | `DOCUMENTO_IDENTIDADE`, `CERTIDAO_NASCIMENTO` | Documento de Identificação |
   | `LAUDO_MEDICO_ASSISTENTE`, `LAUDO_EXAME_COMPLEMENTAR`, relatórios médicos | Laudo Médico (D4) |
   | `AUTOS_PROCESSO_ADMINISTRATIVO` | Processo Administrativo (D4) |
   | os demais (hipossuficiência, decisão do INSS, CadÚnico, contas, receitas…) | Documento Comprobatório |

   O arquivo de vários documentos tem um tipo só (PR 157), então o tipo do arquivo é o do grupo. O PDF assinado que vai
   inteiro, com tipos diferentes, usa o do primeiro documento e mostra o aviso.

2. **A descrição** é o nome do arquivo sem o número e sem a extensão ("PROVA - Laudo médico CID10 F84.0 12-03-2026").
   Ela já sai sem os CIDs protegidos pela Lei 14.289/2022, como o nome.

3. **O limite de 10 MB:** a exportação para o PJe recusa o arquivo acima de 10 MB e diz qual é. A exportação comum (.zip)
   continua com o limite de hoje.

4. **A petição em PDF:** o advogado converte o .docx no Word e entrega o PDF na janela da exportação. O app não tem como
   converter sozinho, e o script confere o PDF exato. A janela mostra o `docxGeradoEm` da peça, para lembrar que o PDF
   tem de ser do .docx protocolável.

### 4.4 O pacote

**Problema.** O script lê hoje um `casos/<caso>.json` escrito à mão, com os caminhos dos PDFs. O pacote tem de trazer o
mesmo conteúdo, gerado pelo app, e ser **imutável**: o que o advogado conferiu é o que vai ao PJe.

**Proposta.** O botão "Exportar para o PJe", na peça gerada e ainda não protocolada, baixa
`PJe - <nome da parte> - <data>.zip`, com:

- `pacote.json`;
- `00. Petição inicial.pdf`;
- os anexos, com os mesmos nomes do .zip de hoje.

```ts
/** pacote.json: o MODELO-DO-CASO do script, com o cabeçalho e a integridade de cada arquivo. */
export interface PacoteDeProtocolo {
  formato: 'pacote-protocolo-pje';
  versao: 1;
  /** UUID do pacote: volta no resultado, para o app não aplicar o resultado de outro pacote. */
  id: string;
  geradoEm: string;                 // DataHoraIso
  aplicativo: 'gerador-pecas-prev';
  casoId: string;
  pecaId: string;                   // RegistroPeca.id
  docxGeradoEm: string;             // a foto do .docx de que o PDF saiu
  dados: DadosNoPje;
  partes: PartesNoPje;
  peticao: ArquivoDoPacote;
  anexos: ArquivoDoPacote[];        // na ordem do .zip
}

export interface ArquivoDoPacote {
  arquivo: string;                  // o nome no .zip
  tipoNoPje: string;
  descricao: string;
  tamanho: number;
  folhas?: number;
  /** SHA-256 do arquivo (WebCrypto). O script recusa o pacote em que um arquivo não bate. */
  sha256: string;
  /** SHA-1 do arquivo (WebCrypto): o endereço do arquivo no repositório do PDPJ (comparação com o PDPJ, seção 5). */
  sha1: string;
  /** Os documentos da ficha que estão no arquivo, com as folhas: é o ArquivoEnviado da proposta dos documentos. */
  documentos: { documentoId: string; folhas?: { inicial: number; final: number } }[];
}
```

- O hash do pacote é **SHA-256** porque o navegador o calcula sem biblioteca (o WebCrypto não tem MD5). O MD5, que é o
  que o PJe mostra, o script calcula e devolve no resultado.
- O script converte o pacote para o modelo que já conhece. O `casos/<caso>.json` escrito à mão continua valendo para
  quem não usa o app.
- **Dados pessoais:** o pacote tem CPF e dados de saúde. Ele é um download local, salvo na pasta do caso, e não passa
  pelo servidor nem pela nuvem (decisão 44: o PJe fica na máquina do advogado).

### 4.5 O resultado

**Problema.** Hoje o script só escreve no terminal e na janela. O que o PJe devolveu precisa voltar ao caso sem
digitação.

**Proposta.** O script grava `resultado.json` ao lado do pacote **em toda saída**, inclusive na falha:

```ts
export interface ResultadoDoProtocolo {
  formato: 'resultado-protocolo-pje';
  versao: 1;
  pacoteId: string;
  /**
   * - protocolado: distribuído; os campos abaixo estão completos.
   * - incerto: o botão Protocolar foi enviado e a resposta não chegou (saída 3 do script). Conferir no PJe.
   * - nao-protocolado: parou antes de assinar, ou no meio da assinatura (`assinados` diz quantos).
   * - ensaio: o rascunho foi montado e conferido; nada assinado.
   */
  situacao: 'protocolado' | 'incerto' | 'nao-protocolado' | 'ensaio';
  /** O id interno do rascunho no PJe ("idProcesso"): para conferir e para o --continuar. */
  idNoSistema?: string;
  numero?: string;                  // "0000000-00.2026.4.05.8100"
  orgaoJulgador?: string;           // "13ª Vara Federal CE"
  instante?: string;                // DataHoraIso, do relógio da máquina, na resposta do PJe
  peticao?: ArquivoProtocolado;
  anexos?: ArquivoProtocolado[];    // na ordem do pacote
  assinados?: number;
  mensagem?: string;                // o motivo da falha ou da incerteza
  executor: { programa: 'integracao-judicial' | 'iusprev'; versao: string };
}

export interface ArquivoProtocolado {
  arquivo: string;
  md5: string;                      // o que o PJe listou, igual ao do arquivo local
  idNosAutos: string;               // o id do documento no PJe, da lista de assinatura
}
```

**De onde vem o id.** A lista de assinatura do PJe (`getUrlAssinaturas`) traz, para cada documento, o `id` e o `md5`.
O script já casa cada id ao arquivo local pelo MD5 (`conferir_integridade`). Basta gravar esse casamento. O primeiro da
lista é a petição (`idDaPeticao`).

**A conferir:** se esse `id` é o número que os autos mostram ("Num. XXXXXXXX – Pág. 1"). No processo protocolado em
11/12/2026, compare os ids do log com os dos autos. Até lá, o app trata o id como confirmado pelo advogado na
importação, e não como dado automático.

### 4.6 Onde o iusprev-flow guarda o resultado

**Proposta.** São os campos da proposta dos documentos (4.4 de lá), com quatro acréscimos:

```ts
// peticao/motor/tipos.ts — a proposta dos documentos, com os acréscimos marcados
export interface ArquivoEnviado {
  nome: string;
  tamanho: number;
  folhas?: number;
  documentos: { documentoId: string; folhas?: { inicial: number; final: number } }[];
  idNosAutos?: string;
  juntadas: Record<string, string>;
  /** + O tipo com que o arquivo foi ao sistema ("Laudo Médico"). Vai também a JuntadaDocumento.tipoInformadoNoSistema. */
  tipoNoSistema?: string;
  /** + Os hashes do arquivo enviado: o SHA-256 do pacote e o MD5 que o PJe listou. Casam o arquivo sem nome nem ordem. */
  sha256?: string;
  md5?: string;
  /** + De onde veio o id: do protocolo automático, digitado, do PDPJ (sugestão). */
  origemDoId?: 'protocolo' | 'digitado' | 'pdpj';
}

export interface ProtocoloDaPeca {
  // ... os de hoje (data, instante, numero, registradoEm, docxGeradoEm, dados, anexos)
  arquivosEnviados?: ArquivoEnviado[];   // proposta dos documentos
  idDaPeticao?: string;                  // proposta dos documentos
  /** + O protocolo eletrônico: onde, o id interno e o pacote que foi. Ausente no protocolo registrado à mão. */
  noSistema?: {
    sistema: 'PJE';
    tribunal: 'TRF5';
    grau: 1;
    idNoSistema: string;
    orgaoJulgador?: string;
    pacoteId: string;
    dados: DadosNoPje;                   // o que foi ao PJe, congelado (como `dados` congela o caso)
    executor: { programa: string; versao: string };
  };
}
```

E no que o protocolo cria no caso (`noCaso`, `processoDoProtocolo`): o `ProcessoJudicial.orgaoJulgador` da base passa a
ser preenchido. Hoje fica vazio, embora o tipo da base o tenha (`bpc-loas/index.ts:70-73`).

**A importação.** Em "Registrar o protocolo", um botão "Ler o resultado do PJe" recebe o `resultado.json` e:

- **`protocolado`:** preenche a data, a hora, o número e os ids. O advogado confere e grava, como hoje. Recusa o
  resultado de outro pacote (`pacoteId`) e o da peça que mudou depois da exportação (`docxGeradoEm`).
- **`incerto`:** não registra nada. Mostra "o protocolo pode ter sido feito; confira no PJe", com o `idNoSistema`.
- **`nao-protocolado` e `ensaio`:** não registram nada. Mostram a mensagem.

Os ids que vierem depois, digitados ou pelo PDPJ, continuam pelo "Completar o protocolo" da proposta dos documentos.

## 5. As travas que atravessam os sistemas

| Risco | Trava |
| --- | --- |
| Protocolar a mesma inicial duas vezes | O script guarda, na pasta do pacote, o resultado `protocolado` ou `incerto` e recusa o mesmo `pacoteId` de novo. O app recusa exportar a peça já protocolada |
| O arquivo mudar entre a conferência e o envio | SHA-256 no pacote; MD5 contra o PJe antes de assinar (já existe) |
| O PDF da petição não ser o da peça | `docxGeradoEm` no pacote e no resultado; a importação recusa se a peça mudou |
| CPF errado | O nome do pacote é comparado com o que o PJe traz da Receita (já existe) |
| Competência mudar entre a geração e o protocolo | A jurisdição é calculada na exportação, com o aviso da 4.1 |
| O resultado incerto virar "não protocolado" | `situacao: 'incerto'` nunca registra e nunca reabre a exportação sem o advogado dizer o que achou no PJe |
| O pacote autorizar o protocolo | Não autoriza: a confirmação é digitada na hora, na máquina do advogado |

## 6. A ordem

Cada item é um PR. Os do iusprev-flow seguem a convenção de lá: branch, PR em português, "Ficou assim" na decisão.

**Neste repositório (`integracao-judicial`):**

- **I1. O pacote e o resultado.** `--pacote <zip>`: abre o .zip numa pasta temporária, confere o SHA-256, converte para
  o modelo do caso e segue o fluxo de hoje. Grava o `resultado.json` em toda saída, com os ids. Recusa o pacote já
  protocolado. Não depende de nada do iusprev-flow: dá para testar com um pacote escrito à mão.
- **I2. A criança: representante e vários assuntos.** O HAR existe desde 11/12/2026: é um rascunho simulado, sem
  protocolo, [mapeado aqui](../DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#segunda-captura-bpc-de-criança-com-representante-e-mpf-11122026). Falta:
  - implementar o representante, vários assuntos e o país de nascimento vazio;
  - estender o teste de replay a esse HAR, até a aba de anexos.
  
  Até lá, o script **recusa** um caso com esses campos, em vez de ignorá-los.
- **I3. O segredo de justiça**, quando houver caso que o peça. Já mapeado na mesma captura: sim/não e um motivo em
  texto.

**No iusprev-flow** (a decisão nova seria a **58** em `docs/triagem-bpc.md`, "O protocolo no PJe pelo pacote"):

- **F1. Os dados no PJe (4.1 e 4.2).** `dadosNoPje`, os catálogos (`ORGAOS_NO_PJE`, `ASSUNTO_NO_PJE`, a tabela de
  tipos da 4.3) e o quadro "No PJe" na revisão. É só leitura, sem gravar nada novo. Depende da decisão 57 estar na
  `main` (PR 170).
- **F2. Exportar para o PJe (4.3 e 4.4).** A janela que recebe o PDF da petição, o limite de 10 MB, o SHA-256 e o
  `pacote.json` ao lado do `montarPacote` de hoje.
- **F3. Ler o resultado (4.5 e 4.6).** Depende do PR 5 da proposta dos documentos (o `ArquivoEnviado`, o "Completar o
  protocolo" e a petição como documento do caso). Os campos novos entram no mesmo PR.
- **No `.iusprev`:** o `noSistema` e os campos novos do `ArquivoEnviado` entram com o PR 7 da proposta dos documentos.

**No iusPrev (fase 2, sem data):** o protocolo como função do conector local, aberto por `iusprev://protocolar`. Antes,
é preciso decidir (D7):

- **o cliente HTTP:** o build exclui `requests` de propósito (`build.ps1:87`). As saídas são incluí-lo, o que muda
  também o `iusprev-mcp.exe` pela DLL comum, ou portar o cliente do script para o `transporte.py`/curl e o `lxml` para
  o `html.parser`, como o `gerid.Pagina` faz;
- **as janelas:** tkinter não vai no executável, então as janelas viram telas do `ui/app.html`;
- **o PowerShell:** o script usa o PowerShell 7 e o iusPrev usa o 5.1, de propósito, por causa do `Cert:` (`gerid.py:96-111`).
  O assinador tem de rodar no 5.1.

**Quando o percurso está pronto:** quando uma inicial de BPC gerada no iusprev-flow for exportada, ensaiada,
protocolada e registrada com os ids, sem digitar nenhum dado do PJe. Na ordem acima, isso fica pronto no F3.

## 7. Decisões do usuário

**Em aberto:**

| | Pergunta | Proposta |
| --- | --- | --- |
| D1 | Onde roda o protocolo agora | O script deste repositório, pelo pacote (fase 1). O iusPrev, depois |
| D2 | O PDF da petição | O advogado converte no Word e o entrega na exportação |
| D3 | A área do direito e o assunto do BPC | "DIREITO PREVIDENCIÁRIO", como em 11/12/2026, salvo se o escritório preferir "DIREITO ASSISTENCIAL". Os assuntos, conferidos na TPU: **11946** (Pessoa com Deficiência) e **11947** (Idoso), filhos de 6114 (Benefício Assistencial) |
| D4 | O tipo dos anexos no PJe | Laudo Médico e Processo Administrativo nos tipos que os têm, e o resto como Documento Comprobatório. É o item das "Pendências" do protocolo da inicial. A alternativa é tudo como Documento Comprobatório, salvo a procuração e a identidade, como no protocolo de 11/12/2026 |
| D5 | A prioridade do TEA | O PJe tem "Pessoa com transtorno do espectro autista". Proposta: um fundamento novo em `FundamentoPrioridade`, pelo CID F84 da parte, e o advogado confirma |
| D6 | O órgão de cumprimento | O CEAB-DJ INSS em toda inicial de BPC, como em 11/12/2026 |
| D7 | Na fase 2, o cliente HTTP no iusPrev | Portar para o curl do `transporte.py`, que já apresenta o A3 e segue o CLAUDE.md de lá |
| D8 | Onde fica esta proposta | Levar ao iusprev-flow como `docs/proposta-protocolo-pje.md`, num PR só de documentação, como a PR 156 |

**Decididas:**

| | Pergunta | Ficou assim |
| --- | --- | --- |
| D9 | O MPF na inicial com parte incapaz | **Entra**, em "Outros participantes", como "FISCAL DA LEI". Vai a primeira das duas linhas "MPF" do PJe, "MINISTERIO PUBLICO FEDERAL - MPF" (03.636.198/0001-92), até eventual mudança (11/12/2026) |
| D10 | Os assuntos secundários | **Concessão (6177)** entra como secundário na inicial de concessão, e **Restabelecimento (6178)** quando for o caso. Os dois são filhos de 6173 (Pedidos Genéricos Relativos aos Benefícios em Espécie), conferidos na TPU. O principal continua 11946 ou 11947 (D3) e vai primeiro (11/12/2026) |

**A conferir fora do app:**

- [ ] Se o `id` da lista de assinatura do PJe é o "Num." que os autos mostram (4.5).
- [x] O código do assunto do BPC ao idoso: 11947 na TPU (conferido em 11/12/2026). Falta ver se o PJe TRF5 o acha
  pela mesma busca.
- [x] Como o PJe pede o representante da parte incapaz: por um botão próprio do polo ativo, com o tipo (REPRESENTANTE,
  TUTOR, CURADOR), o CPF e a parte vinculada (2ª captura, 11/12/2026).
- [ ] Qual dos dois "MINISTÉRIO PÚBLICO FEDERAL - MPF" do PJe é o da SJCE. A D9 usa o 03.636.198/0001-92 até lá; o outro
  é o 26.989.715/0011-84.
- [ ] Se o PJe TRF5 acha o Restabelecimento (6178) pela busca "RESTABELECIMENTO" (D10). O 6177 foi achado por
  "CONCESSÃO" na 2ª captura.
- [ ] De onde o app tira "concessão" ou "restabelecimento" para escolher o assunto secundário (D10): da peça ou do
  benefício cessado da ficha.

## 8. O que ficou de fora

- **Outros tribunais e graus.** O script só conhece o PJe TRF5 1º grau. O `sistema`, o `tribunal` e o `grau` estão no
  modelo para não precisar migrar depois.
- **O mandado de segurança.** A partir de 2027, no Ceará, ele vai ao Núcleo de Justiça 4.0 (decisão 57). Seriam outra
  jurisdição ("Juízos 4.0") e outra classe ("MANDADO DE SEGURANÇA CÍVEL (120)"), com o mesmo pacote.
- **A petição intermediária e o recurso.** Fluxo diferente no PJe, ainda não mapeado. A citação pelo id (4.5 da
  proposta dos documentos) é o que eles mais aproveitam deste trabalho.
- **O MNI** (webservice do PJe). Ele protocola sem rascunho, então não permite ensaio nem conferência antes.
- **Os ids pelo PDPJ.** Continuam úteis para o que outros juntam (a contestação, o laudo pericial), e não para a inicial
  protocolada pelo script, que já volta com os ids.
