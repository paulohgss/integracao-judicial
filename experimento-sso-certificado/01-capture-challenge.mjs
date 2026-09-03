// 01-capture-challenge.mjs
// Experimento B, etapa 1: carrega a página de login do Keycloak e captura o
// desafio (codigoSeguranca, mensagem), a action do form e os cookies da auth-session.
// GET benigno de página pública — não envia credenciais.

import { CONFIG, CookieJar, jarFetch, parseLoginPage, saveState, redact } from './lib.mjs';

const state = crypto.randomUUID();
const params = new URLSearchParams({
  response_type: 'code',
  client_id: CONFIG.clientId,
  redirect_uri: CONFIG.redirectUri,
  state,
  login: 'true',
  scope: 'openid',
});
const url = `${CONFIG.authUrl}?${params}`;

const jar = new CookieJar();
console.log('[01] GET', CONFIG.authUrl, `(client_id=${CONFIG.clientId})`);
const res = await jarFetch(url, { jar, headers: { Accept: 'text/html' } });
console.log('[01] HTTP', res.status);

if (res.status !== 200) {
  const loc = res.headers.get('location');
  console.error('[01] esperado 200; veio', res.status, loc ? `-> ${loc.slice(0, 80)}` : '');
  process.exit(1);
}

const html = await res.text();
const parsed = parseLoginPage(html, url);

if (!parsed.formAction || !parsed.codigoSeguranca || !parsed.mensagem) {
  console.error('[01] falha ao parsear a página. Campos:', {
    formAction: !!parsed.formAction,
    codigoSeguranca: !!parsed.codigoSeguranca,
    mensagem: !!parsed.mensagem,
    hasCertButton: parsed.hasCertButton,
  });
  process.exit(1);
}

const uuid = crypto.randomUUID();
saveState({
  capturedAt: new Date().toISOString(),
  authState: state,
  formAction: parsed.formAction,
  codigoSeguranca: parsed.codigoSeguranca,
  mensagem: parsed.mensagem,
  hasPassword: parsed.hasPassword,
  uuid,
  cookies: jar.toJSON(),
});

console.log('[01] capturado:');
console.log('     formAction       :', parsed.formAction.replace(/(session_code|tab_id|execution)=[^&]+/g, '$1=<…>'));
console.log('     codigoSeguranca  :', redact(parsed.codigoSeguranca));
console.log('     mensagem (desafio):', JSON.stringify(parsed.mensagem));
console.log('     realm exige senha:', parsed.hasPassword);
console.log('     uuid (pjeoffice-code):', redact(uuid));
console.log('     cookies          :', Object.keys(jar.toJSON()).join(', '));
console.log('[01] OK -> state.json. Próximo: node 02-sign-a3.mjs');
