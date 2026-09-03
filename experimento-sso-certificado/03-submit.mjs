// 03-submit.mjs
// Experimento B, etapa 3: entrega a assinatura ao /pjeoffice-rest e submete o form
// de login. Como o formato do `certChain` ainda e incerto, esta etapa SONDA as
// variantes de codificacao ate o servidor parar de reclamar do certificado, e so
// entao submete o login (uma unica vez, para nao arriscar bloqueio de conta).
//
// Uso:
//   node 03-submit.mjs            -> sonda + submete
//   node 03-submit.mjs --dry-run  -> so imprime o request (nada e enviado)
//   PJE_CERTCHAIN_VARIANT=chain-pem node 03-submit.mjs  -> forca uma variante

import {
  CONFIG, CookieJar, jarFetch, loadState, saveState, redactObject, promptHidden,
} from './lib.mjs';

const DRY = process.argv.includes('--dry-run');
const st = loadState();

for (const k of ['mensagem', 'uuid', 'formAction', 'codigoSeguranca', 'cookies']) {
  if (!st[k]) { console.error(`[03] state.json sem "${k}". Rode 01 e 02 antes.`); process.exit(1); }
}
if (!DRY && !st.assinatura64) { console.error('[03] sem assinatura. Rode: pwsh -File 02-sign-mscapi.ps1'); process.exit(1); }

const jar = new CookieJar(st.cookies);
const restUrl = `${CONFIG.realmBase.replace(/\/$/, '')}/pjeoffice-rest`;
const b64 = (s) => Buffer.from(s, 'utf8').toString('base64');

// FORMATO CONFIRMADO pelo codigo-fonte do signer4j (MIT):
//   getCertificateChain64() = base64Encode(Certificates.toByteArray(chain))
//   Certificates.toByteArray = CertificateFactory.generateCertPath(chain).getEncoded("PkiPath")
// PkiPath = SEQUENCE DER de Certificate, ordenada da RAIZ para a FOLHA.
// (base64 de DER solto / PEM davam "Empty input" e "invalid characters".)

/** Fatia um blob DER concatenado em certificados individuais (TLV walk). */
function splitDerCerts(buf) {
  const out = [];
  let off = 0;
  while (off + 2 <= buf.length && buf[off] === 0x30) {
    const b1 = buf[off + 1];
    let len, hdr;
    if (b1 & 0x80) {
      const n = b1 & 0x7f;
      len = 0;
      for (let i = 0; i < n; i++) len = len * 256 + buf[off + 2 + i];
      hdr = 2 + n;
    } else { len = b1; hdr = 2; }
    out.push(buf.subarray(off, off + hdr + len));
    off += hdr + len;
  }
  return out;
}

/** Envelopa bytes numa SEQUENCE DER. */
function derSequence(payload) {
  const len = payload.length;
  let header;
  if (len < 0x80) {
    header = Buffer.from([0x30, len]);
  } else {
    const bytes = [];
    let n = len;
    while (n > 0) { bytes.unshift(n & 0xff); n = Math.floor(n / 256); }
    header = Buffer.from([0x30, 0x80 | bytes.length, ...bytes]);
  }
  return Buffer.concat([header, payload]);
}

const derBlob  = st.certChain64_chain ? Buffer.from(st.certChain64_chain, 'base64') : null;
const derCerts = derBlob ? splitDerCerts(derBlob) : [];           // gravados folha-primeiro
const pkiPathRootFirst = derCerts.length
  ? derSequence(Buffer.concat([...derCerts].reverse())).toString('base64') : null;
const pkiPathLeafFirst = derCerts.length
  ? derSequence(Buffer.concat(derCerts)).toString('base64') : null;

const pemBlocks = (st.certChainPem || '')
  .match(/-----BEGIN CERTIFICATE-----[\s\S]*?-----END CERTIFICATE-----/g) || [];
const joinPem = (arr) => arr.join(String.fromCharCode(10));

const allVariants = [
  ['pkipath-root-first', pkiPathRootFirst],
  ['pkipath-leaf-first', pkiPathLeafFirst],
  ['chain-pem-b64', pemBlocks.length ? b64(joinPem(pemBlocks)) : null],
  ['leaf-pem-b64', st.certLeafPem ? b64(st.certLeafPem) : null],
  ['chain-der-b64', st.certChain64_chain],
  ['leaf-der-b64', st.certChain64_leaf],
];
const only = process.env.PJE_CERTCHAIN_VARIANT;
const variants = allVariants.filter(([name, v]) => v && (!only || name === only));
if (!variants.length) {
  console.error('[03] nenhuma variante de certChain disponivel. Rode 02-sign-mscapi.ps1 (gera PEM).');
  process.exit(1);
}

const restHeaders = {
  'Content-Type': 'application/json',
  Accept: 'application/json, text/plain, */*',
  Origin: new URL(CONFIG.realmBase).origin,
  Referer: `${new URL(CONFIG.realmBase).origin}/`,
  versao: CONFIG.pjeOfficeVersion,
};
const bodyFor = (certChain) => JSON.stringify({
  uuid: st.uuid, mensagem: st.mensagem, assinatura: st.assinatura64, certChain,
});

if (DRY) {
  console.log('[03] 3a) POST', restUrl);
  console.log('     headers:', redactObject(restHeaders));
  console.log('     body   :', redactObject(JSON.parse(bodyFor(variants[0][1]))));
  console.log('     variantes que seriam testadas:', variants.map((v) => v[0]).join(', '));
  console.log('\n[03] --dry-run: nada foi enviado.');
  process.exit(0);
}

// ── 3a) sondar variantes ────────────────────────────────────────────────────
const CERT_ERR = /parse certificate|Empty input|certificate|certChain|base64|invalid character|decode|IllegalArgument/i;
let winner = null, restOk = false, lastResp = null;
for (const [name, value] of variants) {
  const res = await jarFetch(restUrl, { jar, method: 'POST', headers: restHeaders, body: bodyFor(value) });
  const text = await res.text();
  lastResp = { name, status: res.status, text };
  console.log(`[03] 3a) certChain=${name.padEnd(21)} <- ${res.status} ${redactBody(text)}`);
  if (res.status < 400) { winner = name; restOk = true; break; }        // aceito
  if (CERT_ERR.test(text)) continue;                                     // formato errado -> proxima
  // erro diferente (ex.: assinatura invalida): formato provavelmente OK, outro problema
  winner = name; break;
}

if (winner) saveState({ certChainWinner: winner });

if (!restOk) {
  console.log('\n══════════════════════════════════════════');
  console.log('❌ /pjeoffice-rest nao aceitou nenhuma variante de certChain.');
  if (lastResp && !CERT_ERR.test(lastResp.text)) {
    console.log(`   Ultima resposta (variante ${lastResp.name}, ${lastResp.status}) NAO e erro de certificado:`);
    console.log('   ', redactBody(lastResp.text));
    console.log('   -> o formato do cert pode estar certo; o problema e outro (assinatura? correlacao?).');
  } else {
    console.log('   Todas falharam no parse do certificado. Confirme o formato no Experimento A (MITM).');
  }
  console.log('══════════════════════════════════════════');
  console.log('[03] NAO submeti o form de login (evita tentativa/bloqueio).');
  process.exit(1);
}

console.log(`[03] 3a) ✅ /pjeoffice-rest aceitou com certChain=${winner}`);

// ── 3b) submeter o form de login ────────────────────────────────────────────
const cpf = process.env.PJE_CPF;
if (!cpf || cpf === 'seu_cpf') { console.error('[03] defina PJE_CPF com o CPF real para submeter o form.'); process.exit(1); }
const senha = st.hasPassword ? (process.env.PJE_SENHA || (await promptHidden('[03] senha PJe: '))) : '';

const form = new URLSearchParams();
form.set('username', cpf);
if (st.hasPassword) form.set('password', senha);
form.set('pjeoffice-code', st.uuid);
form.set('phrase', '');

console.log('[03] 3b) POST', trunc(st.formAction));
let res = await jarFetch(st.formAction, {
  jar, method: 'POST',
  headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  body: form.toString(),
});
console.log('[03] 3b) <-', res.status, '->', trunc(res.headers.get('location')));

let bodyText = res.status === 200 ? await res.text() : '';
if (res.status === 200 && /kc-otp-login-form|name="otp"/i.test(bodyText)) {
  const otp = process.env.PJE_OTP || (await promptHidden('[03] codigo OTP (TOTP): '));
  const m = bodyText.match(/<form[^>]*id="kc-otp-login-form"[^>]*action="([^"]+)"/i);
  const action = m ? m[1].replace(/&amp;/g, '&') : st.formAction;
  const otpForm = new URLSearchParams({ otp, login: 'Validar' });
  console.log('[03] 3c) POST OTP ->', trunc(action));
  res = await jarFetch(new URL(action, st.formAction).toString(), {
    jar, method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: otpForm.toString(),
  });
  console.log('[03] 3c) <-', res.status, '->', trunc(res.headers.get('location')));
} else if (res.status === 200) {
  const fs = await import('node:fs');
  fs.writeFileSync('last-3b.html', bodyText);
  const title = (bodyText.match(/<title>([^<]*)<\/title>/i) || [])[1] || '(sem title)';
  const hasUser = /name="username"/i.test(bodyText);
  const hasOtp = /name="otp"|otp-login/i.test(bodyText);
  const hasCertBtn = /kc-pje-office|autenticar\(/i.test(bodyText);
  const errs = [...bodyText.matchAll(/(?:kc-feedback-text|alert-error|input-error[^"]*|pf-c-alert__title|error-message|instruction)[^>]*>([^<]{2,200})/gi)].map((m) => m[1].trim()).filter(Boolean);
  const plain = bodyText.replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ');
  const near = [];
  for (const kw of ['inv', 'erro', 'certificad', 'senha', 'nao foi', 'nao possi', 'falh', 'expir', 'bloque', 'incorret']) {
    const i = plain.toLowerCase().indexOf(kw);
    if (i >= 0) near.push(plain.slice(Math.max(0, i - 45), i + 85).trim());
  }
  console.log('[03] 3b) 200 nao-OTP. title:', title);
  console.log('     loginForm(username)?', hasUser, '| otp?', hasOtp, '| botaoCert?', hasCertBtn);
  if (errs.length) console.log('     mensagens:', [...new Set(errs)].slice(0, 6));
  if (near.length) console.log('     contexto :', [...new Set(near)].slice(0, 5));
  console.log('     -> HTML completo salvo em last-3b.html');
}

const loc = res.headers.get('location') || '';
const success = res.status === 302 && /[?&]code=/.test(loc);
saveState({ verdict: success ? 'SUCCESS' : 'FAIL', verdictAt: new Date().toISOString(), lastStatus: res.status });

console.log('\n══════════════════════════════════════════');
if (success) {
  console.log(`✅ SUCESSO: login por certificado ACEITO out-of-band (certChain=${winner}).`);
  console.log('   -> assinatura pode migrar para certificado em nuvem (Experimento C).');
} else {
  console.log('❌ Form de login nao fechou. status:', res.status, '| certChain aceito:', winner);
  console.log('   O /pjeoffice-rest aceitou a assinatura; o passo do form precisa de ajuste');
  console.log('   (correlacao uuid/cookie, ou senha/OTP). Traga a saida para diagnostico.');
}
console.log('══════════════════════════════════════════');

function trunc(s) { return s ? String(s).slice(0, 90) + (String(s).length > 90 ? '…' : '') : '(sem Location)'; }
function redactBody(t) {
  if (!t) return '(vazio)';
  const s = t.replace(/[A-Za-z0-9+/=_-]{40,}/g, '<blob>');
  return s.length > 300 ? s.slice(0, 300) + '…' : s;
}
