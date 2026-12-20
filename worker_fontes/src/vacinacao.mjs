const OBJETO = 'pipeline/entradas/vacinacao/captura.zip';
const LIMITE = 48 * 1024 * 1024;
const encoder = new TextEncoder();

const semCache = { 'cache-control': 'no-store' };
const erro = (status, mensagem) => Response.json({ erro: mensagem }, { status, headers: semCache });
const deBase64 = texto => Uint8Array.from(atob(texto), caractere => caractere.charCodeAt(0));

function recibo(meta, status) {
  return Response.json({ sha256: meta.sha256, capturada_em: meta['capturada-em'], ano_final: Number(meta['ano-final']) }, { status, headers: semCache });
}

export async function receberVacinacao(request, env) {
  if (request.method !== 'PUT') return erro(405, 'A captura aceita apenas envio por PUT');
  if (!env.VACINACAO || !env.VACINACAO_CHAVE_PUBLICA) return erro(503, 'Recepção de vacinação indisponível');

  const assinatura = request.headers.get('x-finbra-assinatura') ?? '';
  if (!/^[A-Za-z0-9+/]{86}==$/.test(assinatura)) return erro(401, 'Assinatura ausente ou inválida');
  const ano = request.headers.get('x-finbra-ano-final') ?? '';
  const capturada = request.headers.get('x-finbra-capturada-em') ?? '';
  const digest = request.headers.get('x-finbra-sha256') ?? '';
  const instante = Date.parse(capturada);
  if (!/^\d{4}$/.test(ano) || !/^[a-f0-9]{64}$/.test(digest) || !Number.isFinite(instante) ||
      capturada !== new Date(instante).toISOString().replace('.000Z', 'Z') || instante > Date.now() + 600_000) {
    return erro(400, 'Metadados inválidos da captura');
  }
  const chave = await crypto.subtle.importKey('raw', deBase64(env.VACINACAO_CHAVE_PUBLICA), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify']);
  const mensagem = encoder.encode(`FINBRA-VACINACAO-V1\n${ano}\n${capturada}\n${digest}`);
  const autenticada = await crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, chave, deBase64(assinatura), mensagem);
  if (!autenticada) return erro(401, 'Assinatura inválida');

  const quantidade = request.headers.get('content-length') ?? '';
  const tamanho = Number(quantidade);
  if (!/^\d+$/.test(quantidade) || tamanho < 4) return erro(411, 'Informe o tamanho do ZIP');
  if (tamanho > LIMITE) return erro(413, 'Captura acima do tamanho aceito');
  if (request.headers.get('content-type') !== 'application/zip') return erro(415, 'Envie a captura em ZIP');

  const anterior = await env.VACINACAO.head(OBJETO);
  if (anterior?.customMetadata?.sha256 === digest) return recibo(anterior.customMetadata, 200);
  if (anterior && capturada <= anterior.customMetadata?.['capturada-em']) return erro(409, 'Já há uma captura mais recente');

  const bytes = new Uint8Array(await request.arrayBuffer());
  if (bytes.length !== tamanho || bytes[0] !== 80 || bytes[1] !== 75 || bytes[2] !== 3 || bytes[3] !== 4) {
    return erro(400, 'O arquivo recebido não é o ZIP informado');
  }
  const real = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), b => b.toString(16).padStart(2, '0')).join('');
  if (real !== digest) return erro(400, 'O ZIP recebido diverge da assinatura');

  const meta = { sha256: digest, 'capturada-em': capturada, 'ano-final': ano };
  const onlyIf = anterior ? new Headers({ 'If-Match': anterior.httpEtag }) : new Headers({ 'If-None-Match': '*' });
  const objeto = await env.VACINACAO.put(OBJETO, bytes, { onlyIf, customMetadata: meta, httpMetadata: { contentType: 'application/zip' } });
  return objeto ? recibo(meta, 201) : erro(409, 'A captura mudou durante o envio');
}
