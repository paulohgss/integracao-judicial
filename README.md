# Integração Judicial: protocolo no PJe sem navegador e sem PJe Office

Ferramenta do escritório para **protocolar petição inicial no PJe pelo terminal**, com o certificado A3 do
advogado. Ela não abre navegador e não depende do PJe Office. Hoje cobre o **PJe do TRF5, 1º grau**. Já foi usada
num protocolo real em 11/12/2026: uma inicial de BPC/LOAS com 22 PDFs (a petição e 21 anexos), distribuída ao JEF de Fortaleza.

O repositório também guarda a pesquisa que tornou isso possível: o login por certificado, a assinatura e o mapa das
telas do PJe. A próxima etapa é ligar o protocolo ao **iusprev-flow**, o gerador de peças previdenciárias do
escritório (ver [Integração com o iusprev-flow](#integração-com-o-iusprev-flow)).

## O que funciona e o que ainda não

| | Situação |
| --- | --- |
| Login no PJe TRF5 1G por certificado A3 + OTP, sem CPF e sem senha | ✅ em uso |
| Montar o rascunho da inicial: dados, assunto, partes, características, petição e anexos em PDF | ✅ em uso |
| Assinar todos os documentos com o A3 e protocolar, com a distribuição confirmada | ✅ em uso (11/12/2026) |
| Retomar um rascunho já montado (`--continuar`) | ✅ em uso |
| Ensaio: monta e confere o rascunho, e para antes de assinar (`--ensaio`) | ✅ em uso |
| Vários assuntos, com o principal conferido | ✅ usado em produção (17/12/2026) |
| Representante da parte, segredo de justiça | 🗺️ mapeados num HAR simulado ([2ª captura](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#segunda-captura-bpc-de-criança-com-representante-e-mpf-11122026)); o script recusa o caso até implementar |
| Polo passivo privado | ❌ ainda não ([modelo](peticionamento/MODELO-DO-CASO.md#o-que-o-modelo-ainda-não-cobre)) |
| Petição intermediária, recurso, outros tribunais e graus | ❌ ainda não |
| Protocolo a partir do iusprev-flow | 📝 proposta ([docs/proposta-integracao-iusprev-flow.md](docs/proposta-integracao-iusprev-flow.md)) |
| Protocolo no PJe TRF3 1G | 🗺️ mapeado e testado offline; o acesso direto pelo script não funciona, por causa da proteção do tribunal ([mapa](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf3.md)) |
| Protocolo no PJe TRF1 1G | 🔎 a entrada responde ao acesso direto; fluxo ainda não mapeado ([verificação](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf1.md)) |
| Protocolo pela API do PDPJ (Jus.br) | 🔎 mapeada, não testada ([comparação](DESCOBERTA-peticao-inicial-pdpj-x-pje-trf5.md)) |

## Uso rápido

Pré-requisitos:

- Windows com o token A3 instalado;
- PowerShell 7 (`pwsh`);
- Python 3.12 ou mais novo, com `pip install requests lxml`.

1. **Prepare o caso.** Copie `peticionamento/caso-modelo.json` para `peticionamento/casos/<caso>.json`, que fica fora
   do git, e preencha. Os campos e as listas de valores do PJe estão em
   [MODELO-DO-CASO.md](peticionamento/MODELO-DO-CASO.md). O caso é validado antes de qualquer acesso ao PJe.
2. **Ensaie.** O ensaio monta o rascunho no PJe, confere o MD5 de cada PDF e para antes de assinar:

   ```powershell
   cd peticionamento
   python protocolar_inicial.py casos\<caso>.json --ensaio
   ```

   Confira o rascunho no navegador, em *Processos não protocolados*.
3. **Protocole.** Assine e protocole o rascunho do ensaio:

   ```powershell
   python protocolar_inicial.py casos\<caso>.json --continuar <idProcesso>
   ```

   O script pede o OTP numa janela e mostra o resumo do processo. Ele só assina e protocola quando você digita
   `PROTOCOLAR`. No fim, mostra o número do processo e o órgão julgador.

Os detalhes estão em [peticionamento/README.md](peticionamento/README.md): as opções, a execução sem terminal e os
códigos de saída. O código `3` quer dizer **resultado incerto**: confira no PJe antes de repetir.

## Como funciona

O PJe 1º grau não tem uma API REST de peticionamento. O cadastro do processo é feito em telas JSF/RichFaces, com
estado no servidor. O script refaz, por HTTP, as mesmas requisições que o navegador faz:

- **`a4j.py`:** um mini-cliente A4J. Ele monta cada formulário como o navegador montaria e aplica as respostas
  parciais à página.
- **`login.py` e `certificado.py`:** o login no SSO do PJe e a assinatura dos documentos, com o certificado A3 da loja
  do Windows. Usam MD5withRSA, como o PJe Office.
- **`teste_replay_har.py`:** roda o script inteiro contra uma gravação real do navegador (HAR) e compara cada
  requisição, campo a campo. Foi assim que o roteiro ficou confiável antes do primeiro protocolo.

O mapa completo, com as armadilhas, está em dois documentos:

- [DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md): o
  protocolo, etapa por etapa. Inclui a armadilha do modo Editor, que troca a petição em PDF por um texto vazio;
- [DESCOBERTA-login-certificado-pjeoffice.md](DESCOBERTA-login-certificado-pjeoffice.md): o login e a assinatura sem o
  PJe Office.

## Segurança

O protocolo é irreversível e é feito em nome do advogado. Por isso o script tem travas, todas descritas em
[DESCOBERTA-protocolo…](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#travas-de-segurança-no-script):

- **nada é assinado sem a confirmação `PROTOCOLAR`**, digitada na hora, a cada execução;
- **antes de assinar,** o MD5 de cada documento no PJe tem de ser igual ao do PDF local, e a petição principal tem de
  estar em PDF;
- **depois do botão Protocolar,** qualquer falha é relatada como **resultado incerto**, nunca como "não protocolado".

Quanto aos dados:

- o repositório é **privado** e não guarda credenciais, certificados, HARs nem sessões (ver `.gitignore`);
- os dados de clientes (`peticionamento/casos/`) e os PDFs ficam fora do git;
- todo o trabalho usa o certificado, o login e a conta do próprio advogado.

## Integração com o iusprev-flow

O iusprev-flow gera as peças previdenciárias do escritório e já sabe quase tudo o que o PJe pede: o CPF da parte, a
competência pela Resolução TRF5 nº 20/2026, o rito, a tutela, a gratuidade, as prioridades, o valor da causa e os
anexos numerados e cortados. A integração proposta tem três passos:

```
iusprev-flow (navegador)            máquina do advogado                       iusprev-flow
────────────────────────            ───────────────────────────────           ─────────────────────────
"Exportar para o PJe"   ──.zip──▶   protocolo (este script; depois, iusPrev)  ──▶   "Registrar o protocolo"
 pacote.json + PDFs                  ensaio → confirmação → protocolo           lê resultado.json
```

O protocolo fica na máquina do advogado, porque o A3 não roda numa página web, e a confirmação continua humana. De
volta, o caso recebe:

- o número do processo;
- o órgão julgador;
- o id de cada documento nos autos, que o PJe entrega na assinatura.

Com isso, as peças seguintes podem citar "id N, fls. X a Y" sem digitação.

A proposta, com o modelo de dados que o iusprev-flow precisa ter, a ordem dos PRs e as decisões em aberto, está em
[docs/proposta-integracao-iusprev-flow.md](docs/proposta-integracao-iusprev-flow.md).

**E o PDPJ?** O Portal de Serviços do Jus.br tem uma API de petição inicial, com dados por código da TPU e documentos
pelo hash. Ela ainda está em desenvolvimento, e a adesão do TRF5 não está confirmada. A comparação campo a campo com o
que fizemos no PJe TRF5 está em
[DESCOBERTA-peticao-inicial-pdpj-x-pje-trf5.md](DESCOBERTA-peticao-inicial-pdpj-x-pje-trf5.md). A conclusão é que o
modelo do iusprev-flow guarde os **códigos da TPU**, que vêm do `tipagem-juridica`, e o SHA-1 dos arquivos, para servir
aos dois caminhos.

## Estrutura do repositório

| Caminho | Conteúdo |
| --- | --- |
| `peticionamento/` | **o script de protocolo**: `protocolar_inicial.py` (CLI), `a4j.py`, `login.py`, `certificado.py` + `assinador.ps1`, `janela.py`, `entrada.py`, `teste_replay_har.py` |
| `peticionamento/MODELO-DO-CASO.md` | os campos do arquivo do caso e as listas de valores do PJe TRF5 1G |
| `peticionamento/caso-modelo.json` | um caso de exemplo, com dados fictícios |
| `DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md` | o mapa do protocolo da inicial, as armadilhas e as travas |
| `DESCOBERTA-protocolo-peticao-inicial-pje1g-trf3.md` | o mesmo fluxo no PJe TRF3, as diferenças e a proteção contra robôs |
| `DESCOBERTA-protocolo-peticao-inicial-pje1g-trf1.md` | verificação inicial do PJe TRF1 |
| `DESCOBERTA-login-certificado-pjeoffice.md` | o mapa do login e da assinatura sem o PJe Office |
| `DESCOBERTA-peticao-inicial-pdpj-x-pje-trf5.md` | a API de petição inicial do PDPJ comparada ao PJe TRF5, campo a campo |
| `docs/proposta-integracao-iusprev-flow.md` | a proposta de integração com o iusprev-flow |
| `experimento-sso-certificado/` | o kit em Node que provou o login por certificado fora do PJe Office (histórico) |

## Histórico da pesquisa

A pesquisa começou pelo login. A pergunta era se dá para autenticar no PJe com o certificado A3 sem o PJe Office.
Deu, e no caminho foram descobertos:

- **o endpoint de autenticação** (`/pjeoffice-rest`, Quarkus), com os campos `uuid`, `mensagem`, `assinatura` e
  `certChain`;
- **o formato do `certChain`:** base64 de um CertPath **PkiPath** (SEQUENCE DER, da raiz para a folha). Foi descoberto
  lendo o código-fonte do `signer4j` (MIT), e não por tentativa e erro;
- **o algoritmo:** o servidor exige **MD5withRSA** e recusa SHA-256;
- **a assinatura de documentos:** o PJe entrega o hash pronto (MD5) e uma URL de envio, e cada documento é assinado e
  enviado à parte. É assim que o botão de assinar assina todas as peças de uma vez;
- **o login sem CPF e sem senha:** só certificado e OTP, como o botão "CERTIFICADO DIGITAL" do navegador. O fluxo
  precisa começar em `pje1g…/pje/login.seam`, e não direto no SSO.

A conclusão inicial foi que reproduzir as telas JSF por HTTP seria frágil demais. Ela mudou com três peças:

1. um cliente A4J que monta os formulários exatamente como o navegador;
2. o teste contra uma gravação real;
3. a conferência do MD5 de cada documento antes de assinar.

Com elas, o protocolo real deu certo. A fragilidade não sumiu: uma mudança de tela no PJe exige uma gravação nova e o
teste de novo.

O kit do experimento de login continua em [experimento-sso-certificado/](experimento-sso-certificado/README.md),
como registro. Para usar o login, use `peticionamento/login.py`.

## Como colaborar com este projeto

O repositório é privado. Para colaborar, peça acesso ao titular. Aqui um erro pode virar um
protocolo indevido em nome de um advogado. Por isso as regras abaixo valem mais que a pressa.

### Regras que não se negociam

1. **Nunca versione dados reais.** Ficam fora do git, sempre:
   - HARs e páginas salvas: têm cookies de sessão, CPFs e assinaturas;
   - arquivos de caso (`peticionamento/casos/`) e PDFs de clientes;
   - certificados, senhas, OTPs e `.env`.

   Antes de cada commit, confira o `git diff --cached`. Nos exemplos, use dados fictícios, como
   em `peticionamento/caso-modelo.json`.
2. **Nunca protocole para testar.** Desenvolva com o teste offline. No PJe real, use
   `--ensaio`: ele monta o rascunho e para antes de assinar. Depois apague o rascunho pelo PJe.
3. **Protocolo só com o advogado titular**, com o certificado dele e com a confirmação
   `PROTOCOLAR` digitada por ele naquela execução. Nenhuma mudança pode pular, automatizar ou
   enfraquecer essa confirmação.
4. **Não afrouxe as travas** sem discutir antes. As travas estão listadas em
   [DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md#travas-de-segurança-no-script):
   - conferência de MD5;
   - modo PDF;
   - lista idêntica antes de assinar;
   - "resultado incerto" depois do Protocolar.

   Na dúvida, o script deve **parar com uma mensagem clara**, e não adivinhar.

### Ambiente

- Windows com o token A3 instalado. O certificado tem de aparecer em `certmgr.msc`, em *Pessoal*.
- PowerShell 7 (`pwsh`) no PATH, para o assinador.
- Python 3.12 ou mais novo, com `pip install requests lxml`.
- Node.js, só para o kit `experimento-sso-certificado/`.

### Teste offline (obrigatório antes de cada commit)

O `peticionamento/teste_replay_har.py` roda o script inteiro contra uma gravação real do
navegador (HAR). Ele não toca o PJe e falha se alguma requisição sair diferente da do navegador:

```powershell
cd peticionamento
python teste_replay_har.py <caminho-do-HAR-do-protocolo>
```

O resultado de referência é **110 requisições casadas e 1 diferença conhecida (#221)**. Essa
diferença vem da ordem assíncrona do navegador. Se aparecer qualquer diferença nova, investigue
antes de seguir.

O HAR não está no repositório, porque tem dados pessoais. Peça ao titular, por canal privado, ou
grave o seu (próxima seção). Não envie HARs por issue, PR ou chat.

### Mapear um fluxo novo (outro tribunal, intermediária, recurso)

1. No navegador, abra as ferramentas do desenvolvedor, aba *Rede*, com "Preservar log" ligado.
   Faça o fluxo completo à mão, uma vez só e sem erros, e exporte o HAR.
2. Escreva o mapa num `DESCOBERTA-<fluxo>.md`, seguindo o modelo dos existentes:
   - tabela de etapas e requisições;
   - armadilhas;
   - o que foi confirmado em produção.

   **Sem dados pessoais** no documento.
3. Implemente reaproveitando `a4j.py` (cliente JSF/RichFaces), `login.py` e `certificado.py`.
4. Crie ou estenda um teste de replay contra o HAR novo, até zerar as diferenças ou explicá-las.
5. Só então rode com `--ensaio` no PJe real. Protocolar de verdade continua sendo decisão do
   advogado titular.

### Onde ajudar

- Itens da seção *Pendências e ideias* de
  [DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf5.md).
- O passo I1 da [proposta de integração com o iusprev-flow](docs/proposta-integracao-iusprev-flow.md): o
  script ler o pacote exportado pelo app e gravar o `resultado.json` com os ids dos documentos.
- O representante da parte (I2 da proposta), necessário no BPC de criança. O mapa já existe:
  falta implementar e estender o replay.
- Petição intermediária, que é o próximo passo natural, e outros tribunais e graus do PJe.
- Identificar o advogado pelo CPF do certificado, lido da extensão ICP-Brasil OID
  `2.16.76.1.3.1`, para conferir que o certificado é o do advogado esperado.
- Testes unitários de `a4j.py`, `entrada.py` e da validação do caso, que não dependam do HAR.

### Convenções

- **Código e documentação em português.** Nomes de funções e mensagens também, como no código
  existente.
- **Mensagens de erro** dizem o que aconteceu, em que estado ficou o processo (nada assinado /
  assinado em parte / protocolo incerto) e o que fazer.
- Toda mudança no formato do caso atualiza o
  [MODELO-DO-CASO.md](peticionamento/MODELO-DO-CASO.md) e a validação `validar_caso`.
- **Uma mudança por branch, com pull request para `main`.** A descrição deve dizer:
  - o que mudou;
  - o resultado do teste offline;
  - se rodou `--ensaio` no PJe real.

  Commits em português, no imperativo ou descritivos, como os do histórico.
- Achou algo novo sobre o PJe (campo, armadilha, comportamento)? Registre no `DESCOBERTA-*.md`
  correspondente. Esse conhecimento é o principal ativo do projeto.
