import assert from 'node:assert/strict';
import { test } from 'node:test';
import { chavePublica, limitarTransporte, origemPermitida, textoLimitado } from '../src/protecao.js';
import { reservarUso } from '../src/cota_ia.js';

function memoria() {
  const objetos = new Map();
  let n = 0;
  return {
    objetos,
    async get(k) {
      const o = objetos.get(k);
      return o ? { etag: o.etag, json: async () => JSON.parse(o.valor) } : null;
    },
    async put(k, valor, { onlyIf }) {
      const o = objetos.get(k);
      if (onlyIf instanceof Headers && onlyIf.get('If-None-Match') === '*' && o) return null;
      if (onlyIf?.etagMatches && onlyIf.etagMatches !== o?.etag) return null;
      const etag = String(++n);
      objetos.set(k, { etag, valor });
      return { etag };
    },
  };
}

test('reservas concorrentes não ultrapassam a cota, inclusive na primeira escrita', async () => {
  const b = memoria();
  const r = await Promise.allSettled(Array.from({ length: 12 }, () => reservarUso(b, 'conta', true, 3, 10)));
  assert.equal(r.filter(x => x.status === 'fulfilled').length, 3);
  assert(r.filter(x => x.status === 'rejected').every(x => x.reason.status === 429));
  assert.deepEqual(JSON.parse(b.objetos.get('conta').valor), { perguntas: 3, chamadas: 3 });
});

test('uma tentativa adicional gasta chamada, mas não outra pergunta', async () => {
  const b = memoria();
  await reservarUso(b, 'conta', true, 1, 2);
  assert.deepEqual(await reservarUso(b, 'conta', false, 1, 2), { perguntas: 1, chamadas: 2 });
  await assert.rejects(reservarUso(b, 'conta', false, 1, 2), { status: 429 });
});
test('falha no R2 não autoriza chamada tarifável', async () => {
  await assert.rejects(reservarUso({ get: async () => { throw Error('falha'); } }, 'conta', true, 3, 3), { status: 503 });
  await assert.rejects(reservarUso({ get: async () => ({ etag: 'e', json: async () => ({ perguntas: -1, chamadas: 0 }) }) }, 'conta', true, 3, 3), { status: 503 });
});

test('limite de corpo conta bytes UTF-8 e funciona sem Content-Length', async () => {
  const req = text => new Request('https://exemplo.test', { method: 'POST', body: text });
  assert.equal(await textoLimitado(req('áé'), 4), 'áé');
  assert.equal(await textoLimitado(req('áé'), 3), null);
  const stream = new ReadableStream({ start(c) { c.enqueue(new Uint8Array(5)); c.enqueue(new Uint8Array(5)); c.close(); } });
  assert.equal(await textoLimitado(new Request('https://exemplo.test', { method: 'POST', body: stream, duplex: 'half' }), 8), null);
});

test('dados públicos continuam aceitos, chaves internas e caminhos inválidos são rejeitados', () => {
  for (const k of ['silver/municipios.parquet', 'gold/downloads/v1.csv.zip', 'gold/versoes/20260101.json']) assert(chavePublica(k));
  for (const k of ['ia/privado.json', 'backups/actions/arquivo', 'bronze/teste', 'gold//arquivo', 'gold/.env', 'silver/../arquivo', 'gold/a\\b', 'gold/a\0b']) assert(!chavePublica(k));
});

test('o rate limiter preserva OPTIONS e a API devolve 429 legível, sem cache', async () => {
  const calls = [];
  const env = { LIMITE_DADOS: { limit: async o => { calls.push(o); return { success: false }; } } };
  const u = new URL('https://exemplo.test/dados/gold/arquivo.parquet');
  assert.equal(await limitarTransporte(new Request(u, {method:'OPTIONS'}), env, u), null);
  const r = await limitarTransporte(new Request(u, { headers: { 'CF-Connecting-IP': '192.0.2.1', Range: 'bytes=0-19' } }), env, u);
  assert.equal(r.status, 429);
  assert.equal(r.headers.get('Retry-After'), '60');
  assert.equal(r.headers.get('Cache-Control'), 'no-store');
  assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*');
  assert.equal(calls.length, 1);
  assert.equal(await limitarTransporte(new Request(u), { LIMITE_DADOS: { limit: async () => ({success:true}) } }, u), null);
});

test('a sessão de IA aceita a origem do site ou cliente sem Origin, não outra origem', () => {
  const u = new URL('https://exemplo.test/api/ia');
  assert(origemPermitida(new Request(u), u));
  assert(origemPermitida(new Request(u, {headers:{Origin:u.origin}}), u));
  assert(!origemPermitida(new Request(u, {headers:{Origin:'https://outro.test'}}), u));
  assert(!origemPermitida(new Request(u, {headers:{Origin:'null'}}), u));
});
