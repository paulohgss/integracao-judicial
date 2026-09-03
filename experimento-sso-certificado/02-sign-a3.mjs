// 02-sign-a3.mjs
// Experimento B, etapa 2: assina a `mensagem` capturada usando o A3 via PKCS#11
// (driver AET SafeSign), FORA do PJe Office. Produz assinatura(base64) e a
// cadeia de certificados(base64), e grava em state.json.
//
// Mecanismo: MD5_RSA_PKCS (equivalente a "MD5withRSA", confirmado no log do PJe Office).
// Requer: `npm install` (graphene-pk11) e token plugado.

import { loadState, saveState, redact, promptHidden } from './lib.mjs';

const LIB = process.env.PKCS11_LIB || 'C:\Windows\System32\aetpkss1.dll';

const st = loadState();
if (!st.mensagem) {
  console.error('[02] state.json sem `mensagem`. Rode antes: node 01-capture-challenge.mjs');
  process.exit(1);
}

let graphene;
try {
  graphene = await import('graphene-pk11');
} catch (e) {
  console.error('[02] falta a dependência nativa. Rode: npm install');
  console.error('     detalhe:', e.message);
  process.exit(1);
}
const { Module, ObjectClass, KeyType } = graphene;

const pin = process.env.PJE_A3_PIN || (await promptHidden('[02] PIN do token A3: '));

// coleta todos os itens de um SessionObjectCollection
function collect(col) {
  const out = [];
  for (let i = 0; i < col.length; i++) out.push(col.items(i));
  return out;
}
function attr(obj, name) {
  try { return obj.getAttribute(name); } catch { return null; }
}

const mod = Module.load(LIB, 'AET SafeSign');
mod.initialize();
let session;
try {
  const slot = mod.getSlots(true).items(0);
  if (!slot) throw new Error('nenhum slot com token presente');
  session = slot.open(2 | 4); // CKF_RW_SESSION | CKF_SERIAL_SESSION
  session.login(pin);

  // chave privada RSA
  const privKeys = collect(session.find({ class: ObjectClass.PRIVATE_KEY, keyType: KeyType.RSA }));
  if (!privKeys.length) throw new Error('chave privada RSA não encontrada no token');
  const privKey = privKeys[0];
  const privId = attr(privKey, 'id'); // Buffer | null

  // assina os BYTES da mensagem (UTF-8) com MD5_RSA_PKCS
  const data = Buffer.from(st.mensagem, 'utf8');
  const sign = session.createSign('MD5_RSA_PKCS', privKey);
  const signature = sign.once(data);
  const assinatura64 = Buffer.from(signature).toString('base64');

  // certificados do token
  const certs = collect(session.find({ class: ObjectClass.CERTIFICATE }))
    .map((c) => ({ der: attr(c, 'value'), id: attr(c, 'id') }))
    .filter((c) => c.der)
    .map((c) => ({ der: Buffer.from(c.der), id: c.id ? Buffer.from(c.id) : null }));
  if (!certs.length) throw new Error('nenhum certificado legível no token');

  // folha primeiro (id casa com a chave)
  const isLeaf = (c) => privId && c.id && Buffer.compare(c.id, Buffer.from(privId)) === 0;
  certs.sort((a, b) => (isLeaf(b) ? 1 : 0) - (isLeaf(a) ? 1 : 0));

  // HIPÓTESE de formato (confirmar no Experimento A):
  const certChain64_leaf = certs[0].der.toString('base64');
  const certChain64_chain = Buffer.concat(certs.map((c) => c.der)).toString('base64');

  saveState({
    signedAt: new Date().toISOString(),
    algoritmo: 'MD5withRSA',
    assinatura64,
    certChain64: certChain64_leaf, // default do 03-submit
    certChain64_leaf,
    certChain64_chain,
    certCount: certs.length,
  });

  console.log('[02] assinado com MD5withRSA (out-of-band, sem PJe Office).');
  console.log('     assinatura64 :', redact(assinatura64));
  console.log('     certs no token:', certs.length);
  console.log('     certChain64   :', redact(certChain64_leaf), '(variante folha; fallback: chain)');
  console.log('[02] OK -> state.json. Próximo: node 03-submit.mjs');
} finally {
  try { session && session.logout(); } catch {}
  try { session && session.close(); } catch {}
  try { mod.finalize(); } catch {}
}
