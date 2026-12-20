import { COD_UF } from './munic_painel';

export type Area = 'financas' | 'trabalho' | 'saude' | 'educacao' | 'munic' | 'clima' | 'assistencia' | 'saneamento' | 'agropecuaria' | 'mobilidade' | 'seguranca' | 'internet' | 'energia' | 'comex' | 'downloads' | 'ia' | 'raiox';

const ufPorCodigo = new Map(Object.entries(COD_UF).map(([uf, cod]) => [String(cod), uf]));
const query = (p: URLSearchParams) => { const s = p.toString(); return s ? `?${s}` : ''; };

const queryCanonica=(p:URLSearchParams)=>{if(!p.has('cod')&&p.has('ente'))p.set('cod',p.get('ente')!);p.delete('ente');return query(p);};

/** O atalho de comparação abre a evolução, preservando lugar, período e indicador. */
export function buscaComparacaoMenu(search: string, area: Area): string {
  const p=new URLSearchParams(search);
  p.delete('vista');
  if(!p.has('cod')&&p.get('ente'))p.set('cod',p.get('ente')==='53'?'5300108':p.get('ente')!);
  if(!p.has('indicador')&&p.get('ind')&&area!=='financas')p.set('indicador',p.get('ind')!);
  if(p.has('ano')&&!p.has('periodo')&&!p.has('mes'))p.set('ano_origem',p.get('ano')!);
  return query(p);
}

/**
 * O lugar acompanha a troca de área, traduzindo cod (Clima/MUNIC) e ente (demais painéis).
 * Ano de edição da MUNIC/ESTADIC não é exercício nem ano de observação: só vale nessa área.
 * Escolhas próprias (indicador, ocupação, pergunta, variável climática) não cruzam áreas.
 */
export function buscaEntreAreas(search: string, origem: Area, destino: Exclude<Area, 'ia' | 'downloads'>): string {
  if (origem === 'downloads') return buscaEntreAreas(search, 'educacao', destino);
  const atual = new URLSearchParams(search);
  const saida = new URLSearchParams();
  if (origem === destino) {
    const chaves = origem === 'comex' ? ['uf','cod','ano','ind','fluxo'] : origem === 'raiox' ? ['uf','cod','ano','tema','rede'] : origem === 'munic' ? ['pesq', 'uf', 'cod', 'ano'] : origem === 'clima' ? ['uf', 'cod', 'ano', 'variavel'] : origem === 'educacao' ? ['uf', 'cod', 'ente', 'ano', 'ind', 'rede'] : ['saneamento','agropecuaria','mobilidade','seguranca','internet','energia','comex'].includes(origem) ? ['uf','cod','ente','ano','ind','ordem'] : origem === 'assistencia' ? ['uf', 'cod', 'mes', 'ano', 'ano_pib', 'medida'] : ['uf', 'ente', 'ano'];
    for (const k of chaves) if (atual.get(k)) saida.set(k, atual.get(k)!);
    if (['financas', 'trabalho', 'saude'].includes(origem) && atual.get('cod') && !saida.has('ente')) saida.set('ente', atual.get('cod') === '5300108' ? '53' : atual.get('cod')!);
    return queryCanonica(saida);
  }
  const porCod = origem === 'clima' || origem === 'munic' || origem === 'assistencia' || origem === 'educacao' || origem === 'saneamento' || (origem === 'agropecuaria' || origem === 'mobilidade' || origem === 'seguranca' || origem === 'internet' || (origem === 'energia' || origem === 'comex'));
  const codigoPedido = (atual.get('cod') ?? atual.get(porCod ? 'cod' : 'ente') ?? atual.get('ente'))?.trim() ?? '';
  const ufPedida = (atual.get('uf') ?? '').trim().toUpperCase();
  const codigo = codigoPedido || (origem === 'munic' && atual.get('pesq') === 'estadic' && ufPedida in COD_UF ? String(COD_UF[ufPedida]) : '');
  const ufCodigo = ufPorCodigo.get(codigo) ?? (/^\d{7}$/.test(codigo) ? ufPorCodigo.get(codigo.slice(0, 2)) : undefined);
  // O prefixo serve só para preencher uma UF ausente. Ele não prova que o município existe:
  // pedidos conflitantes ou desconhecidos seguem intactos para a validação do destino avisar.
  const uf = ufPedida || ufCodigo || '';
  const governo = ufPorCodigo.has(codigo);
  const df = codigo === '53' || codigo === '5300108';
  if (uf) saida.set('uf', uf);

  if (destino === 'munic') {
    if (governo || df || (uf === 'DF' && !codigo)) {
      saida.set('pesq', 'estadic');
      saida.set('cod', codigo && !df ? codigo : '53');
    } else if (codigo) saida.set('cod', codigo);
  } else if (destino === 'raiox') {
    if (codigo && !governo) saida.set('cod',codigo);
  } else if (destino === 'clima' || destino === 'assistencia' || destino === 'educacao' || destino === 'saneamento' || (destino === 'agropecuaria' || destino === 'mobilidade' || destino === 'seguranca' || destino === 'internet' || (destino === 'energia' || destino === 'comex'))) {
    if (df) saida.set('cod', '5300108');
    else if (codigo && !governo) saida.set('cod', codigo);
  } else if (codigo) {
    if (df) saida.set('ente', '53');
    else if (destino === 'financas' || !governo) saida.set('ente', codigo);
  }

  const anoAtual = new Date().getFullYear();
  // A área de origem pode ter aberto a edição mais recente por falta do ano pedido.
  // A área de destino consulta a própria cobertura antes de decidir qual ano mostrar.
  const ano = [atual.get('ano_pedido'), atual.get('ano')].find(valor =>
    valor && /^\d{4}$/.test(valor) && Number(valor) >= 2013 && Number(valor) <= anoAtual);
  if (ano && origem !== 'munic' && destino !== 'munic') saida.set('ano', ano);
  return queryCanonica(saida);
}

/** Links antigos da IA mantêm a conversa e o recorte, que a própria página explica antes de aplicar. */
export function buscaIaLegada(search: string, tema?: string): string {
  const p = new URLSearchParams(search);
  if (tema) p.set('paineis', tema);
  return queryCanonica(p);
}

/** Downloads municipais: mantém tema/UF, explicando à parte os governos estaduais. */
export function buscaParaDownloads(search: string, origem: Area): string {
  if (origem === 'downloads') return search;
  if (origem === 'ia') return '';
  const atual = new URLSearchParams(search);
  const geo = new URLSearchParams(buscaEntreAreas(search, origem, 'educacao'));
  const saida = new URLSearchParams(origem === 'raiox' ? undefined : {area: origem === 'munic' ? 'gestao' : origem});
  const codigo = geo.get('cod') ?? atual.get('cod') ?? atual.get('ente') ?? '';
  const ufCodigo = ufPorCodigo.get(codigo) ?? (/^\d{7}$/.test(codigo) ? ufPorCodigo.get(codigo.slice(0,2)) : undefined);
  const uf = ufCodigo ?? (geo.get('uf') ?? '').trim().toUpperCase();
  if (uf in COD_UF) saida.set('uf', uf);
  const cod = codigo === '53' ? '5300108' : codigo;
  if (cod && /^\d{7}$/.test(cod)) saida.set('cod', cod);
  const ente = atual.get('ente') ?? atual.get('cod') ?? '';
  if ((/^\d{2}$/.test(ente) && ente !== '53') || (origem === 'munic' && atual.get('pesq') === 'estadic' && uf !== 'DF')) saida.set('governo','1');
  if (origem === 'educacao' && ['todas','publica','municipal','estadual','federal','privada'].includes(atual.get('rede') ?? '')) saida.set('rede', atual.get('rede')!);
  return query(saida);
}
