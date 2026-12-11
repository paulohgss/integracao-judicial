# Peticionamento — petição inicial no PJe 1G TRF5 pelo terminal

Script que faz, por HTTP, o mesmo caminho do navegador no **Cadastro de processo** do PJe 1º grau
do TRF5. Os passos são: dados iniciais, assunto, partes, características, petição e anexos,
assinatura e protocolo. Ele **não abre navegador nem precisa do PJe Office**.

O roteiro foi tirado do protocolo real capturado em
`../pje1g-trf5-protocolo-pet-inicial/*.har` e é conferido contra ele pelo `teste_replay_har.py`.

## Arquivos

| arquivo | o que faz |
|---|---|
| `protocolar_inicial.py` | o roteiro (CLI) |
| `a4j.py` | mini-cliente JSF/RichFaces (A4J): lê a página, monta os postbacks como o navegador e aplica as respostas parciais |
| `login.py` | login no SSO do PJe por certificado + OTP, sem CPF e sem senha, conforme `../DESCOBERTA-login-certificado-pjeoffice.md` |
| `certificado.py` + `assinador.ps1` | assinatura com o certificado A3 do repositório do Windows (MD5withRSA/PKCS#1, a mesma do PJe Office) |
| `janela.py` | janelas do OTP, da confirmação (com o resumo e a conferência) e dos avisos de sucesso/erro |
| `entrada.py` | leitura segura do OTP e da confirmação por arquivo (sem terminal interativo) |
| `teste_replay_har.py` | teste offline: roda o roteiro contra o HAR e compara cada requisição, campo a campo |
| `casos/*.json` | dados de cada processo. **Fora do git** (CPF de cliente). Modelo: `MODELO-DO-CASO.md` e `caso-modelo.json` |

## Uso

```powershell
cd F:\github\integracao-judicial\peticionamento

# 1) ENSAIO: monta o rascunho completo no PJe e PARA. Não assina, não protocola.
python protocolar_inicial.py casos\<caso>.json --ensaio

# 2) Para valer: monta o rascunho, mostra o resumo e só assina e protocola
#    se você digitar PROTOCOLAR.
python protocolar_inicial.py casos\<caso>.json
```

O login é como o botão **CERTIFICADO DIGITAL**: o certificado assina o desafio, o formulário vai
sem usuário e sem senha, e depois o PJe pede o **código OTP**, numa janela (ou use `PJE_OTP`).

Janelas: OTP; confirmação, que mostra o resumo do PJe e a conferência dos documentos e só libera
o botão depois de digitado `PROTOCOLAR`; e um aviso final de **sucesso** (com o número do processo)
ou de **erro** (com a etapa e o motivo). Com `--sem-janela`, tudo é feito pelo terminal. O token pode pedir o PIN
no login e na assinatura. A senha só é pedida se o SSO recusar o login apenas com certificado; nesse
caso o CPF sai do próprio certificado (ou de `PJE_CPF`) e a senha pode vir de `PJE_SENHA`.

Para retomar um rascunho já montado (confere os documentos com a pasta e segue para assinar):

```powershell
python protocolar_inicial.py casos\<caso>.json --continuar <idProcesso>
```

Sem terminal interativo, `PJE_OTP_ARQUIVO` e `PJE_CONFIRMA_ARQUIVO` fazem o script esperar o OTP
e a confirmação gravados nesses arquivos. A confirmação tem de ser `PROTOCOLAR <idProcesso>` (o
número do rascunho aparece no log). Um arquivo que já existia quando a espera começou é apagado e
não vale. Os arquivos podem estar em UTF-8 ou UTF-16 (o `>` do PowerShell 5).

Se houver mais de um certificado AC OAB válido no Windows, o script para e lista os certificados.
Escolha um pela impressão digital em `PJE_CERT_THUMB`. O mesmo certificado do login assina os
documentos.

Códigos de saída: `0` protocolado (ou ensaio concluído), `1` falha sem protocolo, `130` cancelado
com Ctrl+C antes de assinar, **`3` resultado incerto**. O código 3 quer dizer que o botão
Protocolar já tinha sido enviado quando algo falhou. Confira no PJe antes de rodar de novo.

**Cuidado com o modo Editor:** num rascunho reaberto, a aba de documentos vem com "Editor" marcado
em vez de "PDF". Qualquer envio do formulário nesse estado troca a petição PDF por um texto vazio
do editor. O script marca PDF antes de qualquer outro envio e confere o MD5 dos documentos antes
de assinar.

Cada execução cria **um rascunho novo** em *Processos não protocolados*. Ao repetir o ensaio,
apague os rascunhos anteriores pelo PJe.

## Arquivo do caso

Cada processo é um `casos/<caso>.json` (pasta fora do git). O modelo de dados completo está em
**[MODELO-DO-CASO.md](MODELO-DO-CASO.md)**: os campos, quais são obrigatórios, os valores padrão, as
regras de preenchimento, os valores aceitos pelo PJe TRF5 e o que ainda não é suportado. Para
começar, copie [`caso-modelo.json`](caso-modelo.json), que tem dados fictícios.

## Segurança

- O protocolo é irreversível. Por isso, sem `--ensaio`, o script só assina depois que você
  digita `PROTOCOLAR`.
- Antes de assinar, o script confere se o MD5 de cada documento no PJe bate com o do PDF local.
- HAR, `casos/` e segredos estão no `.gitignore`.

## Teste offline

```bash
python teste_replay_har.py ../pje1g-trf5-protocolo-pet-inicial/protocolando-peticao-inicial-pje1g-trf5.har
```

Resultado atual: 110 requisições casadas com o HAR, até o número do processo. Sobra **1 diferença**,
que é esperada: na captura, o usuário escolheu o tipo do anexo seguinte antes do "gravar" do
anterior terminar. As entradas do HAR que o script não reproduz são consultas de progresso de
upload, atualizações de tela e downloads depois do protocolo.

### Detalhes do navegador que o `a4j.py` reproduz (achados no replay)

- As respostas A4J entram no DOM por `outerHTML`, ou seja, pelo parser HTML5. Num `<form>` dentro
  de outro, a tag interna é ignorada e o `</form>` dela "fecha" o externo. Isso decide quais
  campos cada postback envia (`_anotar_forms`).
- `A4J.Query.appendParameter` junta os campos num objeto por nome e sobrescreve um valor vazio
  anterior (`_query_a4j`).
- Os `<form>:_link_hidden_` e `<form>:j_idcl` do próprio form não vão no postback.
- O Dropzone mostra o nome com espaços normalizados, mas o upload envia o nome original.
