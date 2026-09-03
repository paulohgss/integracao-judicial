// lib.mjs — utilitários compartilhados do experimento SSO-certificado.
// Sem dependências além do Node core. Foco: cookie jar simples, fetch com jar,
// parser da página de login do Keycloak, montagem do payload SSO e redação de logs.

import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
export const STATE_PATH = join(HERE, 'state.json');

export const CONFIG = {
  authUrl:
    process.env.PJE_AUTH_URL ||
    'https://sso.cloud.pje.jus.br/auth/realms/pje/protocol/openid-connect/auth',
  clientId: process.env.PJE_CLIENT_ID || 'pje-trf5-1g',
  redirectUri:
    process.env.PJE_REDIRECT_URI || 'https://pje1g.trf5.jus.br/pje/login.seam',
  // Base do realm; usado para resolver `enviarPara` (ex. /pjeoffice-rest).
  realmBase:
    process.env.PJE_REALM_BASE ||
    'https://sso.cloud.pje.jus.br/auth/realms/pje',
  userAgent:
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36',
  pjeOfficeVersion: process.env.PJE_OFFICE_VERSION || '2.5.16',
};

// ── state ────────────────────────────────────────────────────────────────
export function loadState() {
  if (!existsSync(STATE_PATH)) return {};
  try {
    return JSON.parse(readFileSync(STATE_PATH, 'utf8'));
  } catch {
    return {};
  }
}
export function saveState(patch) {
  const next = { ...loadState(), ...patch };
  writeFileSync(STATE_PATH, JSON.stringify(next, null, 2));
  return next;
}

// ── cookie jar ─────────────────────────────────────────────────────────────
export class CookieJar {
  constructor(initial = {}) {
    this.cookies = { ...initial };
  }
  updateFrom(res) {
    const list = res.headers.getSetCookie
      ? res.headers.getSetCookie()
      : [res.headers.get('set-cookie')].filter(Boolean);
    for (const sc of list) {
      const [nv] = sc.split(';');
      const i = nv.indexOf('=');
      if (i > 0) this.cookies[nv.slice(0, i).trim()] = nv.slice(i + 1).trim();
    }
  }
  header() {
    return Object.entries(this.cookies)
      .map(([k, v]) => `${k}=${v}`)
      .join('; ');
  }
  toJSON() {
    return this.cookies;
  }
}

// ── fetch com jar (redirect manual, para inspecionar 302) ───────────────────
export async function jarFetch(url, { jar, method = 'GET', headers = {}, body } = {}) {
  const h = { 'User-Agent': CONFIG.userAgent, ...headers };
  if (jar) {
    const c = jar.header();
    if (c) h['Cookie'] = c;
  }
  const res = await fetch(url, { method, headers: h, body, redirect: 'manual' });
  if (jar) jar.updateFrom(res);
  return res;
}

// ── parser da página de login do Keycloak ──────────────────────────────────
export function parseLoginPage(html, pageUrl) {
  const out = {};
  const form =
    html.match(/<form[^>]*id="?loginForm"?[^>]*action="([^"]+)"/i) ||
    html.match(/<form[^>]*action="([^"]+)"[^>]*id="?loginForm/i);
  if (form) {
    const action = form[1].replace(/&amp;/g, '&');
    out.formAction = new URL(action, pageUrl).toString();
  }
  const btn = html.match(/autenticar\('([^']+)'\s*,\s*'([^']+)'\)/);
  if (btn) {
    out.codigoSeguranca = btn[1];
    out.mensagem = btn[2];
  }
  out.hasCertButton = /kc-pje-office|botao-certificado/i.test(html);
  out.hasPassword = /name="password"/i.test(html);
  return out;
}

// ── payload SSO enviado ao /pjeoffice-rest (HIPÓTESE — confirmar no Experimento A) ──
// Campos derivados do bytecode de PjeSSOAuthenticatorTask$SSOPayload:
// { uuid, mensagem, assinatura(base64), certChain(base64) }.
export function buildSsoPayload({ uuid, mensagem, assinatura64, certChain64 }) {
  return {
    uuid,
    mensagem,
    assinatura: assinatura64,
    certChain: certChain64,
  };
}

// Alternativa de nomes vista em PjeWebClient (para fallback do 03-submit):
export function buildSsoPayloadAlt({ uuid, mensagem, assinatura64, certChain64 }) {
  return {
    uuid,
    mensagem,
    assinatura: assinatura64,
    cadeiaCertificado: certChain64,
    cadeiaDeCertificadosBase64: certChain64,
    versao: CONFIG.pjeOfficeVersion,
  };
}

// ── redação para logs (nunca imprimir segredos inteiros) ────────────────────
export function redact(v, keep = 8) {
  if (v == null) return v;
  const s = String(v);
  if (s.length <= keep * 2) return `<${s.length}ch>`;
  return `${s.slice(0, keep)}…<${s.length}ch>…${s.slice(-4)}`;
}
export function redactObject(o) {
  const SENS = /assinatura|certchain|cadeia|codigoseguranca|cookie|senha|password|pin|otp|token|uuid|mensagem|code|session/i;
  const walk = (x) => {
    if (Array.isArray(x)) return x.map(walk);
    if (x && typeof x === 'object')
      return Object.fromEntries(
        Object.entries(x).map(([k, v]) => [
          k,
          SENS.test(k) ? redact(v) : typeof v === 'object' ? walk(v) : v,
        ]),
      );
    return x;
  };
  return walk(o);
}

// ── prompt de terminal (para PIN/OTP quando não vierem por env) ──────────────
export async function promptHidden(question) {
  const { createInterface } = await import('node:readline');
  return new Promise((resolve) => {
    const rl = createInterface({ input: process.stdin, output: process.stdout });
    const onData = (ch) => {
      const s = String(ch);
      if (s === '\n' || s === '\r' || s === '') return;
      process.stdout.write('\x1b[2K\x1b[200D' + question + '*'.repeat(rl.line.length));
    };
    process.stdin.on('data', onData);
    rl.question(question, (ans) => {
      process.stdin.off('data', onData);
      rl.close();
      process.stdout.write('\n');
      resolve(ans);
    });
  });
}
