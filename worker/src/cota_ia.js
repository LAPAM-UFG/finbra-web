// Reserva antes de cada chamada tarifável. O R2 é fortemente consistente;
// If-None-Match (*) protege a primeira escrita, e ETag protege as seguintes.
export class CotaIaError extends Error {
  constructor(status, mensagem) {
    super(mensagem);
    this.status = status;
  }
}

export async function lerUso(bucket, chave) {
  const objeto = await bucket.get(chave);
  if (!objeto) return { uso: { perguntas: 0, chamadas: 0 }, etag: null };
  const uso = await objeto.json();
  if (!Number.isSafeInteger(uso?.perguntas) || uso.perguntas < 0
      || !Number.isSafeInteger(uso?.chamadas) || uso.chamadas < 0
      || !objeto.etag) throw new Error('Contador inválido');
  return { uso, etag: objeto.etag };
}

export async function reservarUso(bucket, chave, nova, maxPerguntas, maxChamadas) {
  try {
    for (let tentativa = 0; tentativa < 8; tentativa++) {
      const { uso, etag } = await lerUso(bucket, chave);
      if (nova && uso.perguntas >= maxPerguntas) throw new CotaIaError(429, `limite de ${maxPerguntas} perguntas por dia atingido`);
      if (uso.chamadas >= maxChamadas) throw new CotaIaError(429, 'limite diário de consultas atingido');
      const atualizado = { perguntas: uso.perguntas + (nova ? 1 : 0), chamadas: uso.chamadas + 1 };
      const onlyIf = etag ? { etagMatches: etag } : new Headers({ 'If-None-Match': '*' });
      const gravado = await bucket.put(chave, JSON.stringify(atualizado), {
        httpMetadata: { contentType: 'application/json' }, onlyIf,
      });
      if (gravado) return atualizado;
    }
    throw new CotaIaError(429, 'Há muitas consultas simultâneas. Tente novamente em instantes.');
  } catch (e) {
    if (e instanceof CotaIaError) throw e;
    // Sem cota verificável não se faz uma chamada que possa gerar custos.
    throw new CotaIaError(503, 'Não foi possível verificar a cota da IA. Tente novamente em instantes.');
  }
}
