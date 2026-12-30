// Proteções do transporte: são independentes da base pública e da identidade do usuário.
export async function textoLimitado(request, maxBytes) {
  const declared = request.headers.get('Content-Length');
  if (declared !== null && Number(declared) > maxBytes) return null;
  if (!request.body) return '';
  const reader = request.body.getReader();
  const decoder = new TextDecoder();
  let bytes = 0;
  let texto = '';
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return texto + decoder.decode();
      bytes += value.byteLength;
      if (bytes > maxBytes) {
        await reader.cancel().catch(() => {});
        return null;
      }
      texto += decoder.decode(value, { stream: true });
    }
  } finally {
    reader.releaseLock();
  }
}

// Os dois hosts (domínio próprio e workers.dev) passam pelo mesmo Worker.
// O Cloudflare aplica o limite aproximado por localização. Sem binding no dev/teste,
// não há limitação; em produção ambos os bindings estão declarados no Wrangler.
export async function limitarTransporte(request, env, url) {
  const dados = url.pathname.startsWith('/dados/') || url.pathname === '/api/dados' || url.pathname.startsWith('/api/dados/');
  const ia = url.pathname === '/api/ia' || url.pathname.startsWith('/api/ia/');
  if ((!dados && !ia) || request.method === 'OPTIONS') return null;
  // Mesmo o rate limiter fica intocado durante a pausa da IA.
  if (ia && env.IA_HABILITADA !== 'true') return null;
  const binding = dados ? env.LIMITE_DADOS : env.LIMITE_IA;
  if (!binding) return null;
  const ip = request.headers.get('CF-Connecting-IP') || 'sem-ip';
  const { success } = await binding.limit({ key: `${dados ? 'lapam-dados' : 'lapam-ia'}:${ip}` });
  if (success) return null;
  return new Response(JSON.stringify({ erro: { codigo: 'limite_requisicoes', mensagem: 'Muitas requisições. Tente novamente em instantes.' } }), {
    status: 429,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'Retry-After': '60',
      ...(dados ? { 'Access-Control-Allow-Origin': '*' } : {}),
    },
  });
}

// Não normaliza chaves para outras pastas. As camadas públicas continuam abertas,
// mas não se servem segmentos ocultos, chaves vazias, separadores alternativos
// nem strings de controle; arquivos internos nunca devem ser colocados nessas camadas.
export function chavePublica(chave) {
  return /^(silver|gold)\//.test(chave)
    && !/[\\\u0000-\u001f\u007f]/.test(chave)
    && !chave.includes('..')
    && chave.split('/').every(p => p && !p.startsWith('.'));
}

// A API de IA tem sessão; não deve aceitar POST/PUT/DELETE de outra origem no navegador.
// Clientes legítimos sem Origin continuam sujeitos ao JWT do Cloudflare Access.
export function origemPermitida(request, url) {
  const origem = request.headers.get('Origin');
  if (!origem) return true;
  try {
    const o = new URL(origem);
    return o.origin === url.origin || (url.hostname === 'localhost' && o.hostname === 'localhost');
  } catch {
    return false;
  }
}
