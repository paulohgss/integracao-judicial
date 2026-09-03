// 04-cloud-cert.mjs
// Experimento C (stub): trocar a fonte da assinatura do A3 local por uma API de
// certificado em NUVEM (ex. BirdID/Soluti, NeoID/Serpro). A ideia é reusar 01 e 03
// e substituir apenas a etapa 02: assinar a mesma `mensagem` via API remota,
// autorizada pelo celular do titular, e gravar assinatura64 + certChain64 no state.
//
// Este arquivo é um ESQUELETO: preencha o provedor quando tiver conta/credenciais.
// A superfície típica de um provedor de nuvem:
//   1) OAuth2/OIDC do provedor  -> access_token do titular
//   2) POST /signatures { hashAlgo, data|hash, credentialId } -> pede autorização push no app
//   3) polling/callback         -> devolve a assinatura (base64) e a cadeia (base64)
//
// IMPORTANTE: mantenha MD5withRSA aqui também, pois é o que o PJe espera para o desafio.
// Muitos provedores de nuvem NÃO expõem MD5 (só SHA-256). Se for o caso, este é
// justamente um limite a registrar: talvez o desafio precise ser assinado como hash
// cru, ou o Experimento C só feche se o servidor do PJe aceitar SHA-256 (a testar).

import { loadState, saveState, redact } from './lib.mjs';

const PROVIDER = process.env.CLOUD_PROVIDER || 'birdid'; // birdid | neoid | ...

async function signWithCloud({ mensagem }) {
  // TODO: implementar por provedor. Retornar { assinatura64, certChain64 }.
  throw new Error(
    `[04] provedor "${PROVIDER}" não implementado. ` +
    `Implemente signWithCloud() com o fluxo OAuth + /signatures do seu provedor.`,
  );
}

const st = loadState();
if (!st.mensagem) {
  console.error('[04] state.json sem `mensagem`. Rode: node 01-capture-challenge.mjs');
  process.exit(1);
}

try {
  const { assinatura64, certChain64 } = await signWithCloud({ mensagem: st.mensagem });
  saveState({
    signedAt: new Date().toISOString(),
    algoritmo: 'MD5withRSA',
    source: `cloud:${PROVIDER}`,
    assinatura64,
    certChain64,
  });
  console.log('[04] assinado via nuvem:', PROVIDER);
  console.log('     assinatura64:', redact(assinatura64));
  console.log('[04] OK -> state.json. Próximo: node 03-submit.mjs');
} catch (e) {
  console.error(e.message);
  process.exit(1);
}
