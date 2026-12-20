import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { atender } from '../src/index.mjs';

const url = 'https://finbra-fontes.test/vacinacao/captura';
const pacote = Uint8Array.of(80, 75, 3, 4, 42);
const digest = createHash('sha256').update(pacote).digest('hex');
const ano = '2025';
const emUtc = minutos => new Date(Date.now() - minutos * 60000).toISOString().replace(/\.\d{3}Z$/, 'Z');
const recente = emUtc(1);

async function ambiente() {
  const par = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  const publica = Buffer.from(await crypto.subtle.exportKey('raw', par.publicKey)).toString('base64');
  let atual;
  let escritas = 0;
  const env = {
    VACINACAO_CHAVE_PUBLICA: publica,
    VACINACAO: {
      async head(chave) {
        assert.equal(chave, 'pipeline/entradas/vacinacao/captura.zip');
        return atual;
      },
      async put(chave, dados, opcoes) {
        assert.equal(chave, 'pipeline/entradas/vacinacao/captura.zip');
        assert.deepEqual(dados, pacote);
        assert.equal(opcoes.onlyIf.get('If-None-Match'), '*');
        atual = { customMetadata: opcoes.customMetadata, httpEtag: '"teste"' };
        escritas++;
        return atual;
      },
    },
  };
  async function pedido({ data = recente, conteudo = pacote, assinado = true, sha = digest } = {}) {
    const mensagem = new TextEncoder().encode(`FINBRA-VACINACAO-V1\n${ano}\n${data}\n${sha}`);
    const assinatura = assinado ? await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, par.privateKey, mensagem) : new Uint8Array(64);
    return new Request(url, {
      method: 'PUT', body: conteudo,
      headers: {
        'content-type': 'application/zip', 'content-length': String(conteudo.length),
        'x-finbra-ano-final': ano, 'x-finbra-capturada-em': data, 'x-finbra-sha256': sha,
        'x-finbra-assinatura': Buffer.from(assinatura).toString('base64'),
      },
    });
  }
  return { env, pedido, escritas: () => escritas };
}

test('valida a assinatura e o ZIP antes de escrever a captura do notebook', async () => {
  const { env, pedido, escritas } = await ambiente();
  assert.equal((await atender(new Request(url), env)).status, 405);
  assert.equal((await atender(await pedido({ assinado: false }), env)).status, 401);
  assert.equal((await atender(await pedido({ conteudo: Uint8Array.of(80, 75, 3, 4, 0) }), env)).status, 400);
  assert.equal(escritas(), 0);
  const resposta = await atender(await pedido(), env);
  assert.equal(resposta.status, 201);
  assert.equal((await resposta.json()).sha256, digest);
  assert.equal(escritas(), 1);
});

test('repetir o envio é seguro e uma captura anterior não substitui a mais recente', async () => {
  const { env, pedido, escritas } = await ambiente();
  assert.equal((await atender(await pedido(), env)).status, 201);
  assert.equal((await atender(await pedido(), env)).status, 200);
  assert.equal((await atender(await pedido({ data: emUtc(10), sha: '1'.repeat(64) }), env)).status, 409);
  assert.equal(escritas(), 1);
});
