# Modelo de dados do caso (`casos/<caso>.json`)

Tudo o que o script precisa para protocolar uma petição inicial no PJe TRF5 1º grau vem de um
arquivo JSON por processo. Ponto de partida: [`caso-modelo.json`](caso-modelo.json), com dados
fictícios. Copie-o para `casos/` (pasta **fora do git**, porque tem CPF e dados de clientes) e
preencha.

## Regra geral dos textos

Os campos de "texto do PJe" são comparados com as opções da tela **sem acento, sem diferença de
maiúsculas e com espaços normalizados**, mas o texto tem de ser a **opção inteira**. Por exemplo,
`"Petição Inicial"` casa com a opção `Petição inicial`, mas `"Petição"` não casa com nada. Se o
texto não existir, o script para com uma mensagem que lista as opções disponíveis.

## Campos

| campo | obrigatório | tipo | o que é / regra |
|---|---|---|---|
| `pasta` | não | texto | Pasta dos PDFs. Os `arquivo` relativos são procurados nela. Padrão: a pasta do próprio JSON. |
| `titulo` | não | texto | Nome exibido no início da execução. Padrão: nome do arquivo JSON. |
| `cpf_advogado` | não | texto | Só é usado se o SSO recusar o login apenas com certificado e pedir a senha. Sem ele, o CPF sai do certificado. |
| `area_direito` | **sim** | texto do PJe | Área do direito (aba Dados iniciais). |
| `jurisdicao` | **sim** | texto do PJe | Seção/subseção, no formato `UF / Cidade` (ex. `CE / Fortaleza`). |
| `classe` | **sim** | texto do PJe | Classe judicial **com o código** entre parênteses, como aparece na tela (ex. `PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)`). As classes disponíveis dependem da área e da jurisdição. |
| `assunto.busca` | **sim** | texto | Termo digitado na pesquisa de assuntos (ex. `BENEFICIO ASSISTENCIAL`). |
| `assunto.codigo` | **sim** | número | Código do assunto na tabela do CNJ. O script escolhe, no resultado da pesquisa, a linha com esse código exato (ex. `11946` = Pessoa com Deficiência). |
| `assuntos` | no lugar de `assunto` | lista de `{busca, codigo}` | Para mais de um assunto. **O primeiro é o principal.** Depois de incluir, o script confere na grade do PJe se estão lá exatamente esses códigos e se o primeiro é o marcado como principal; se não, para. O código tem de aparecer na primeira página da busca. Ex.: `[{"busca": "BENEFICIO ASSISTENCIAL", "codigo": 11946}, {"busca": "CONCESSÃO", "codigo": 6177}]` |
| `polo_ativo` | **sim** | lista | Autores. Ver [Partes](#partes). |
| `polo_passivo` | **sim** | lista | Réus. Ver [Partes](#partes). |
| `outros_participantes` | não | lista | Ex. órgão de cumprimento. Ver [Partes](#partes). |
| `justica_gratuita` | **sim** | `true`/`false` | Pedido de justiça gratuita. |
| `tutela_liminar` | **sim** | `true`/`false` | Pedido de liminar ou antecipação de tutela. |
| `valor_causa` | **sim** | texto | Valor no formato brasileiro, como se digita na tela: `"47.301,80"`. |
| `prioridades` | não | lista de textos do PJe | Prioridades de tramitação (ex. `["Pessoa com deficiência"]`). Padrão: nenhuma. |
| `peticao_inicial` | **sim** | documento | A petição principal. Ver [Documentos](#documentos). |
| `anexos` | **sim** | lista de documentos | Os demais documentos, **na ordem em que devem aparecer**. Pode ser `[]`. |

Campos começados por `_` (ex. `_obs`) são ignorados e servem para anotações.

### Partes

**`polo_ativo`** — pessoa física, buscada pelo CPF na base do PJe/Receita:

| campo | obrigatório | regra |
|---|---|---|
| `cpf` | **sim** | Com ou sem pontuação. O script confere se o nome civil foi encontrado e se o CPF aparece no polo depois de inserido. |
| `tipo_parte` | não | Texto do PJe. Padrão: `AUTOR`. |

**`polo_passivo`** — **órgão público**, pela pesquisa de órgão público do PJe:

| campo | obrigatório | regra |
|---|---|---|
| `orgao` | **sim** | Nome do órgão, usado no log e como termo de busca padrão. |
| `cnpj` | **sim** | Com pontuação, **exatamente como o PJe exibe** (ex. `29.979.036/0001-40`). A linha certa do resultado é escolhida pelo CNPJ, passando pelas páginas do resultado se preciso. |
| `busca` | não | Termo digitado na pesquisa (ex. `INSS`). Padrão: o valor de `orgao`. |

**`outros_participantes`** — também órgão público, com os mesmos campos do polo passivo e mais:

| campo | obrigatório | regra |
|---|---|---|
| `participacao` | **sim** | Texto do PJe: `ÓRGÃO DE CUMPRIMENTO` ou `FISCAL DA LEI`. |

### Documentos

| campo | obrigatório | regra |
|---|---|---|
| `arquivo` | **sim** | Caminho do PDF, absoluto ou relativo a `pasta`. |
| `tipo` | **sim** nos anexos; na petição, padrão `Petição Inicial` | Texto do PJe para o tipo de documento. |
| `descricao` | não | Descrição exibida no PJe. Padrão: o nome do arquivo sem `.pdf`. |

Validações feitas antes de acessar o PJe:
- Só as chaves deste modelo são aceitas (além das começadas por `_`). Um campo desconhecido,
  inclusive os [propostos](#campos-propostos-ainda-não-aceitos-pelo-script), recusa o caso.
- O arquivo tem de existir, ser `.pdf` e ter **no máximo 10 MB** (limite do PJe).
- Dois anexos não podem ter o **mesmo nome de arquivo**, porque o PJe identifica a linha do
  upload pelo nome.

Antes de assinar, o MD5 de cada documento no PJe é comparado com o do arquivo local: os
documentos têm de ser exatamente estes, sem nenhum a mais ou a menos.

## O que o modelo ainda NÃO cobre

- Polo ativo que não seja pessoa física por CPF (empresa, órgão).
- Polo passivo pessoa física ou pessoa jurídica **privada**: só órgão público.
- Representante, tutor ou curador de parte e segredo de justiça. Já estão
  mapeados na [segunda captura](../DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#segunda-captura-bpc-de-criança-com-representante-e-mpf-11122026),
  com os campos propostos abaixo, mas o script ainda não os executa.
- Parte **criança** com o "País de nascimento" vazio no PJe: não testado. Com um adulto, o campo vazio
  não impediu a inclusão (17/12/2026).
- Endereço de parte sem cadastro no PJe.
- Petição principal digitada no editor do PJe: só PDF.
- Outros tribunais e graus: só PJe TRF5 1º grau.

### Campos propostos (ainda não aceitos pelo script)

Para o BPC de criança. Enquanto o script não os implementar, a validação os **recusa**:
um caso com eles não deve rodar como se não existissem. A validação aceita só as chaves deste
modelo (e as começadas por `_`), então um erro de digitação também é recusado.

| campo | tipo | regra |
|---|---|---|
| `polo_ativo[].representante` | `{cpf, tipo, nome?}` | `tipo`: texto do PJe, `REPRESENTANTE`, `TUTOR` ou `CURADOR`. O nome vem da Receita, e o `nome`, se houver, é conferido como o da parte |
| `polo_ativo[].nacionalidade` | texto do PJe | É o campo "País de nascimento" da tela. Usado só se o PJe o trouxer vazio. Padrão: `Brasil` |
| `segredo_justica` | `{motivo}` | `motivo`: o texto da tela, um dos dois da lista abaixo. Ausente: processo público |

## Valores encontrados no PJe TRF5 1G

São as listas da captura de 12/2026. O PJe pode mudar; na dúvida, rode `--ensaio`.

**`area_direito`**: DIREITO ADMINISTRATIVO E OUTRAS MATÉRIAS DE DIREITO PÚBLICO · DIREITO AMBIENTAL ·
DIREITO ASSISTENCIAL · DIREITO CIVIL > (COISAS, EMPRESAS, FAMÍLIA, FATOS JURÍDICOS, OBRIGAÇÕES,
PESSOAS JURÍDICAS, PESSOAS NATURAIS, RESPONSABILIDADE CIVIL, SUCESSÕES) · DIREITO DA CRIANÇA E DO
ADOLESCENTE · DIREITO DA SAÚDE · DIREITO DO CONSUMIDOR · DIREITO DO TRABALHO · DIREITO ELEITORAL ·
DIREITO INTERNACIONAL · DIREITO MARÍTIMO · DIREITO PENAL · **DIREITO PREVIDENCIÁRIO** · DIREITO
PROCESSUAL CIVIL E DO TRABALHO · DIREITO PROCESSUAL PENAL · DIREITO TRIBUTÁRIO · DIREITO À EDUCAÇÃO ·
QUESTÕES DE ALTA COMPLEXIDADE, GRANDE IMPACTO E REPERCUSSÃO · REGISTROS PÚBLICOS

**`jurisdicao`** (CE): CE / Crateús · **CE / Fortaleza** · CE / Iguatu · CE / Itapipoca ·
CE / Juazeiro do Norte · CE / Limoeiro do Norte · CE / Maracanaú · CE / Quixadá · CE / Sobral ·
CE / Tauá. Não existe "Caucaia": ela foi processada como CE / Fortaleza e distribuída ao JEF
Fortaleza. Também há AL, PB, PE, RN, SE e os Juízos 4.0.

**`classe`** (com área Previdenciário e jurisdição CE / Fortaleza), as mais usadas:
**PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL (436)** · PROCEDIMENTO COMUM CÍVEL (7) · MANDADO DE
SEGURANÇA CÍVEL (120) · CUMPRIMENTO DE SENTENÇA (156) · TUTELA ANTECIPADA ANTECEDENTE (12135) ·
TUTELA CAUTELAR ANTECEDENTE (12134) · PRODUÇÃO ANTECIPADA DA PROVA (193) · EXIBIÇÃO DE DOCUMENTO OU
COISA CÍVEL (228) · PETIÇÃO CÍVEL (241). (São 62 ao todo.)

**`prioridades`**: Doença terminal · Juízo 100% Digital · **Pessoa com deficiência** · Pessoa com
transtorno do espectro autista · Pessoa em situação de rua · Pessoa idosa (60+) · Pessoa idosa (80+) ·
Quilombola · Ré(éu) presa(o)

**`tipo_parte`** (polo ativo): AUTOR

**`participacao`**: ÓRGÃO DE CUMPRIMENTO · FISCAL DA LEI

**`representante.tipo`** (lista do PJe; os outros servem a outros casos): REPRESENTANTE · TUTOR ·
CURADOR · PROCURADOR · ADVOGADO · TESTEMUNHA

**`segredo_justica.motivo`** (os textos da tela, que citam o CPC de 1973):
- `Lei 5.869/73 Art.155 I - Exigência do interesse público.`
- `Lei 5.869/73 Art.155 II - Casamento, filiação, separação, divórcio, alimentos e guarda de menores.`

**Assuntos já vistos**: 11946 Pessoa com Deficiência e 11947 Idoso (busca `BENEFICIO ASSISTENCIAL`);
6177 Concessão, em Pedidos Genéricos Relativos aos Benefícios em Espécie (busca `CONCESSÃO`, 14
resultados em 2 páginas). 6178 Restabelecimento, no mesmo grupo, conferido na TPU mas ainda não buscado
no PJe.

**`tipo` dos documentos**, os mais usados num processo previdenciário:
- petição: **Petição inicial** (é a lista da petição principal, com 146 tipos);
- anexos: **Instrumento de Procuração** · **Documento de Identificação** · **Documento
  Comprobatório** · Laudo Médico · Processo Administrativo · Documentos Diversos · Outros
  Documentos · Planilha de Cálculo · Substabelecimento do Autor/Recorrente (a lista dos anexos tem
  129 tipos e é um pouco diferente da lista da petição).

**Órgãos já usados** (CNPJ como o PJe exibe):

| órgão | CNPJ | busca |
|---|---|---|
| INSTITUTO NACIONAL DO SEGURO SOCIAL - INSS | 29.979.036/0001-40 | INSS |
| CEAB-DJ INSS (órgão de cumprimento) | 29.979.036/0014-65 | INSS |
| MINISTERIO PUBLICO FEDERAL - MPF (fiscal da lei) | 03.636.198/0001-92 | MPF |

A busca "MPF" traz também "MINISTÉRIO PÚBLICO FEDERAL - MPF" (26.989.715/0011-84). A linha da
tabela foi a escolhida na simulação de 11/12/2026, sem protocolo. **Qual das duas é a da SJCE
ainda não foi confirmado.** Pela D9 da proposta, vai a primeira até eventual mudança.

## Exemplo (dados fictícios)

Ver [`caso-modelo.json`](caso-modelo.json).
