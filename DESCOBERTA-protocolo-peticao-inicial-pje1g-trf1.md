# Protocolo de petição inicial no PJe 1G TRF1: verificação inicial

> **Situação (17/12/2026):** só a entrada pública foi verificada, sem login. O fluxo do protocolo **ainda não foi
> mapeado**.

| Verificação | TRF1 | TRF5 (já em uso) | TRF3 |
|---|---|---|---|
| Acesso direto, sem navegador, à página de login | **responde** em cerca de 1 s | responde | sem resposta |
| Versão do PJe | 2.13.3.0 (build de 04/12/2026) | 2.11.2.0-47 | 2.13.2.1_trf3_037 |
| Login | SSO nacional, cliente `pje-trf1-1g` | SSO nacional, `pje-trf5-1g` | SSO nacional, `pje-trf3-1g` |
| Página de login no formato que o `login.py` espera | sim | sim | a mesma página do SSO, não conferida com o `login.py` |

O TRF1 é candidato a usar o script do TRF5. O que falta saber:

- se o PJe continua respondendo ao script **depois** do login (só a entrada foi testada);
- se o certificado com OTP basta, sem CPF e senha, como no TRF5;
- as diferenças nas telas. A versão é mais nova que a do TRF5 e próxima da do TRF3, então os
  [ajustes do TRF3](DESCOBERTA-protocolo-peticao-inicial-pje1g-trf3.md#ajustes-para-o-script-aceitar-o-trf3) podem valer;
- jurisdições, classes, tipos de documento e limite do PDF.

Próximo passo: uma gravação do navegador (HAR) de um protocolo simulado, **sem assinar e sem protocolar**.
