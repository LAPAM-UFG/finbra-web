import type { Linha } from './api';
export const valor = (v: unknown): number | null => typeof v === 'number' && Number.isFinite(v) ? v : null;
export const quociente = (n: unknown, d: unknown): number | null => {
  const a = valor(n), b = valor(d);
  return a !== null && b !== null && b > 0 ? a / b : null;
};
export const pc = (r: Linha | undefined, campo: string, real = false) =>
  quociente(r?.[campo + (real ? '_pc_real_num' : '_pc_num')], r?.['populacao_' + campo]);
export const dependencia = (r: Linha | undefined) =>
  quociente(r?.fpm__receita_corrente_num, r?.fpm__receita_corrente_den);
export const classificar = (rows: Linha[], indicador: (r: Linha) => number | null) => {
  const lista = rows.map(r => ({r, v: indicador(r)})).filter((x): x is {r: Linha;v: number} => x.v !== null)
    .sort((a,b) => b.v-a.v || String(a.r.nome).localeCompare(String(b.r.nome), 'pt-BR') || Number(a.r.cod_ibge)-Number(b.r.cod_ibge));
  let pos = 0; return lista.map((x,i) => { if (i === 0 || lista[i-1].v !== x.v) pos = i+1; return {...x,pos}; });
};
export function grupoPc(rows: Linha[], campo: string): number | null {
  let n=0,d=0;
  for (const row of rows) {
    const a=valor(row[campo+'_pc_num']), b=valor(row['populacao_'+campo]);
    if(a!==null && b!==null && b>0) { n+=a; d+=b; }
  }
  return quociente(n,d);
}
export function grupoDep(rows: Linha[]): number | null {
  let n=0,d=0;
  for(const row of rows) {
    const a=valor(row.fpm__receita_corrente_num),b=valor(row.fpm__receita_corrente_den);
    if(a!==null && b!==null && b>0){n+=a;d+=b;}
  }
  return quociente(n,d);
}
