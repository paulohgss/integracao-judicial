# Protocolo de petição inicial no PJe 1G TRF3: mapa e diferenças para o TRF5

> **Situação (17/12/2026):** mapeado por uma gravação do navegador (HAR, fora do git) e testado **offline**
> contra o script do TRF5. **Nada foi feito pelo script no TRF3.** O tribunal não responde a acessos
> que não venham de um navegador (ver [Proteção contra robôs](#proteção-contra-robôs)).

## O que foi gravado

Simulação no PJe 1G do TRF3, versão `2.13.2.1_trf3_037` (build de 14/12/2026): Procedimento Comum Cível (7),
assunto 6118, um autor pessoa física, réu INSS, petição e 2 anexos em PDF. São 282 requisições, do login até a
tela "Protocolar Inicial". Os 3 documentos foram assinados; o botão **Protocolar não foi acionado**.

Não aparecem na gravação, e continuam sem mapa no TRF3: JEF, mais de um assunto, outros participantes, prioridade,
representante, segredo de justiça gravado, e a resposta do protocolo.

## Conclusão

O PJe é o mesmo sistema, com o mesmo fluxo e quase os mesmos campos. O roteiro do TRF5 rodou contra a gravação até a
conferência do MD5 dos documentos, com 3 ajustes pequenos. O obstáculo não é o PJe, é a proteção na frente dele.

| Etapa | Resultado do roteiro do TRF5 contra a gravação do TRF3 |
|---|---|
| Dados iniciais | igual |
| Assunto | igual |
| Partes (com o "Tipo da Parte") | igual, depois do ajuste 1 |
| Características | igual |
| Petição principal | funciona, depois do ajuste 2; um campo a mais no envio (ver abaixo) |
| Anexos (testado com 1) | muda o nome do campo do arquivo (ajuste 3) |
| Lista para assinar e conferência do MD5 | igual |
| Envio das assinaturas | não aparece no HAR (é feito pelo PJe Office); endereço e algoritmo são os mesmos do TRF5 |
| Conclusão da assinatura | resposta compatível com a conferência do script: atualiza `divArquivos` e a lista volta vazia |
| Protocolar | botão `formBotoesAcao:btnProtocolar`, o mesmo; resposta não gravada |

## Login

- Mesmo SSO nacional (`sso.cloud.pje.jus.br`, realm `pje`), cliente **`pje-trf3-1g`**: certificado e depois OTP.
- Na gravação o formulário foi com usuário e senha preenchidos. No TRF5 eles podem ir vazios; no TRF3 isso **não foi
  testado**.
- Depois do login, o PJe abre o quadro de avisos, e não o painel.

## Ajustes para o script aceitar o TRF3

1. **`if` no fim da inclusão da parte.** A resposta traz
   `fecharVinculacaoParteProcesso(); reinicializarHeader(); if(typeof notificarRetificacaoPartesConcluida === 'function'){…}`.
   O `a4j.py` não executa nada quando há condicional, e o polo não é atualizado. Essa função não existe na página: basta
   descartar o bloco `if(typeof X === 'function'){…}` quando `X` não está definida.
2. **Código da Akamai dentro das respostas.** A resposta do upload da petição traz `<script … async defer>`, que não é XML
   válido, e o leitor a recusa.
3. **Campo do arquivo no anexo.** No TRF3 é `file`; no TRF5 é `file[]`.

Também será preciso tirar do código o endereço fixo do TRF5 (`login.py`, `protocolar_inicial.py`,
`teste_replay_har.py`). No envio da petição principal o script manda `cbTDDecoration:cbTD` (tipo do documento), e o
navegador não mandou; o efeito disso não foi testado.

## Diferenças nos dados do caso

| Campo | TRF5 | TRF3 |
|---|---|---|
| Jurisdição | seção e cidade (`CE / Fortaleza`) | `Subseção Judiciária de <cidade>`; 105 opções em SP e MS |
| JEF ou vara | definido pela classe | **definido pela jurisdição**: cada cidade tem em geral duas opções, e a do juizado termina em `(Juizado Especial Federal Cível)` |
| Capital de SP | – | não há opção geral: `(Varas Previdenciárias)`, `(Varas Cíveis)`, `(Juizado Especial Federal Cível)`, `(Varas Criminais)`, `(Varas de Execuções Fiscais)` |
| Classe | 7 e 436 | 7 nas varas; a lista do JEF não foi gravada |
| Tipo da procuração | `Instrumento de Procuração` | `Procuração/substabelecimento sem reserva de poderes` (ou `com reserva`) |
| Outros tipos | `Documento de Identificação`, `Documento Comprobatório` | os mesmos |
| Tamanho do PDF | 10 MB | **50 MB** |
| Tipo da parte, polo ativo | AUTOR e mais 3 | AUTOR, SUCESSOR, SUCEDIDO, ESPÓLIO, CRIANÇA INTERESSADA, LITISCONSORTE e outros |
| INSS | CNPJ 29.979.036/0001-40, PGF/AGU | mesmo CNPJ; representado pela Procuradoria-Regional Federal da 3ª Região |
| Competência exibida | CÍVEL | CÍVEL+PREVIDENCIÁRIO |

- Os valores internos das listas mudam entre os tribunais. A escolha **pelo texto**, que o script já faz, continua certa.
- Prioridades no TRF3: doença grave, doença terminal, idoso(a), maior de 80 anos, incapaz, menor, deficiência (auditiva,
  física, mental, visual, visual e auditiva), transtorno do espectro autista, situação de rua, réu preso e outras.
- O órgão de cumprimento do INSS não foi incluído na simulação. Falta saber se o TRF3 o usa.

## Proteção contra robôs

O TRF3 está atrás da Akamai, com detecção de robôs:

- cookies `_abck`, `ak_bmsc`, `bm_sz` e `bm_sv`;
- um script de cerca de 680 KB, carregado em cada página e injetado até numa resposta interna do PJe.

Testes de 17/12/2026, por `curl` (IPv4, IPv6, HTTP/1.1) e pela sessão do nosso script: a conexão segura abre e **nenhum
byte volta** em 15 a 45 s. No navegador, no mesmo horário, o site funcionou. A explicação mais provável é o filtro; o
tribunal não devolve uma mensagem que confirme isso.

**Decisão de projeto: não contornar essa proteção** (imitar a assinatura de um navegador, forjar ou reaproveitar os
cookies dela). O caminho do TRF5, Python direto no PJe, fica descartado no TRF3 enquanto o tribunal não liberar.

### Caminhos possíveis

| Caminho | A favor | A conferir |
|---|---|---|
| **Assistente no navegador do advogado**: ele entra no PJe normalmente, e uma extensão preenche o rascunho na própria página; a conferência, a assinatura e o protocolo continuam com ele | aproveita este mapa; usa o navegador e a sessão reais | se as regras de uso do TRF3 permitem preenchimento automatizado |
| **PDPJ (Jus.br)** | canal nacional, o mesmo para vários tribunais | se aceita petição inicial para o TRF3; ainda não testado ([comparação](DESCOBERTA-peticao-inicial-pdpj-x-pje-trf5.md)) |
| **Autorização do TRF3** para acesso por programa | permitiria reaproveitar o script | pedido formal ao tribunal |

### Assistente no navegador: como funcionaria (ideia, nada implementado)

O Python não fala com o tribunal. Ele prepara o caso, e uma extensão do Chrome preenche as telas que o advogado abriu.

1. **Python, no computador:** lê o caso, faz as conferências que já existem (PDFs, tamanho, duplicados, campos) e gera um
   pacote com os dados e os PDFs.
2. **Advogado, no Chrome:** entra no PJe com certificado e OTP e abre um processo novo.
3. **Extensão, num painel ao lado da página:** recebe o pacote, preenche os campos, anexa os PDFs com tipo e descrição e
   compara o que ficou no PJe com o caso.
4. **Advogado:** confere, assina pelo PJe Office e clica em Protocolar.

| | Script (TRF5) | Extensão (TRF3) |
|---|---|---|
| Quem acessa o tribunal | o Python | o Chrome do advogado, com o login dele |
| Quem assina e protocola | o script, depois do `PROTOCOLAR` | o advogado, na tela do PJe |

Limites:

- não guarda senha, não usa o certificado e não aciona os botões de assinar e de protocolar;
- não disfarça o que faz: se a proteção do tribunal a barrar, o uso para;
- os cookies do navegador não são passados para o Python: seria contornar a proteção.

Primeira versão sugerida: só dados iniciais e assunto. Partes e documentos vêm depois, se ela funcionar bem.

Antes de escrever código: confirmar se o TRF3 permite preenchimento automático no navegador do próprio advogado.
