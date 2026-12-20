import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buscaComparacaoMenu, buscaEntreAreas, buscaIaLegada, type Area } from '../src/navegacao';
import { caminhoAtivoMenu, menuDoPainel } from '../src/menus_paineis';

const params = (q: string) => Object.fromEntries(new URLSearchParams(q));
const gruposMenu = (area: Area) => menuDoPainel(area, pt => pt);

test('rankings internos destacam o atalho lateral em todas as áreas que o oferecem', () => {
  const areas: Area[] = ['trabalho', 'saude', 'educacao', 'assistencia', 'saneamento', 'agropecuaria', 'mobilidade', 'seguranca', 'internet', 'energia', 'comex', 'clima'];
  for (const area of areas) {
    const raiz = area === 'saude' ? '/datasus' : '/' + area;
    assert.equal(caminhoAtivoMenu(raiz + '/comparar', '?vista=ranking', gruposMenu(area)), raiz + '/rankings', area);
    assert.equal(caminhoAtivoMenu(raiz + '/comparar', '?vista=evolucao', gruposMenu(area)), raiz + '/comparar', area);
  }
  assert.equal(caminhoAtivoMenu('/comparar', '?vista=ranking', gruposMenu('financas')), '/rankings');
  assert.equal(caminhoAtivoMenu('/munic/comparar', '?vista=ranking', gruposMenu('munic')), '/munic/comparar');
});

test('o menu sai do ranking sem apagar território, período, indicador e filtros da fonte', () => {
  const search = '?vista=ranking&uf=PR&cod=4101101&periodo=2024&comparar_com=2023&indicador=taxa&base=historico&rede=publica';
  const q = params(buscaComparacaoMenu(search, 'educacao'));
  assert.deepEqual(q, { uf: 'PR', cod: '4101101', periodo: '2024', comparar_com: '2023', indicador: 'taxa', base: 'historico', rede: 'publica' });
  assert.deepEqual(params(buscaComparacaoMenu('?ente=53&ano=2024&ind=taxa&vista=ranking', 'saude')), { ente: '53', cod: '5300108', ano: '2024', ind: 'taxa', indicador: 'taxa', ano_origem: '2024' });
  assert.ok(!('indicador' in params(buscaComparacaoMenu('?ind=taxa&vista=ranking', 'financas'))));
});

test('município acompanha a troca entre Clima, Saúde, Trabalho e Finanças', () => {
  const clima = '?uf=GO&cod=5208707&ano=2024&variavel=temperatura';
  for (const destino of ['saude', 'trabalho', 'financas'] as const) {
    assert.deepEqual(params(buscaEntreAreas(clima, 'clima', destino)), { uf: 'GO', cod: '5208707', ano: '2024' });
  }
  assert.deepEqual(params(buscaEntreAreas('?ente=5208707&ano=2024&indicador=receita_bruta', 'financas', 'clima')), { uf: 'GO', cod: '5208707', ano: '2024' });
});

test('a edição da MUNIC fica na pesquisa, sem apagar a cidade nas outras áreas', () => {
  const munic = '?pesq=munic&uf=GO&cod=5208707&ano=2021&var=x';
  assert.deepEqual(params(buscaEntreAreas(munic, 'munic', 'saude')), { uf: 'GO', cod: '5208707' });
  assert.deepEqual(params(buscaEntreAreas(munic, 'munic', 'clima')), { uf: 'GO', cod: '5208707' });
  assert.deepEqual(params(buscaEntreAreas('?uf=GO&ente=5208707&ano=2025', 'trabalho', 'munic')), { uf: 'GO', cod: '5208707' });
});

test('governo estadual abre ESTADIC e seus próprios dados financeiros; saúde e clima usam a UF', () => {
  assert.deepEqual(params(buscaEntreAreas('?ente=52&ano=2024', 'financas', 'munic')), { uf: 'GO', pesq: 'estadic', cod: '52' });
  for (const q of ['?pesq=estadic&uf=GO&cod=52&ano=2024', '?pesq=estadic&uf=GO&ano=2024']) {
    assert.deepEqual(params(buscaEntreAreas(q, 'munic', 'clima')), { uf: 'GO' });
    assert.deepEqual(params(buscaEntreAreas(q, 'munic', 'trabalho')), { uf: 'GO' });
    assert.deepEqual(params(buscaEntreAreas(q, 'munic', 'saude')), { uf: 'GO' });
    assert.deepEqual(params(buscaEntreAreas(q, 'munic', 'financas')), { uf: 'GO', cod: '52' });
  }
});

test('DF traduz o código territorial e não vira Brasil', () => {
  assert.deepEqual(params(buscaEntreAreas('?ente=53&ano=2024', 'saude', 'clima')), { uf: 'DF', cod: '5300108', ano: '2024' });
  assert.deepEqual(params(buscaEntreAreas('?cod=5300108&ano=2024', 'clima', 'financas')), { uf: 'DF', cod: '53', ano: '2024' });
  for (const q of ['?ente=53', '?uf=DF', '?ente=5300108']) {
    assert.deepEqual(params(buscaEntreAreas(q, 'saude', 'munic')), { uf: 'DF', pesq: 'estadic', cod: '53' });
  }
});

test('UF agregada continua agregada, sem virar governo estadual', () => {
  for (const destino of ['financas', 'saude', 'trabalho', 'munic', 'clima'] as const) {
    const origem = destino === 'clima' ? 'saude' : 'clima';
    assert.deepEqual(params(buscaEntreAreas('?uf=go', origem, destino)), { uf: 'GO' });
  }
});

test('ano=ultimo só acompanha abas da própria Saúde', () => {
  assert.equal(params(buscaEntreAreas('?uf=GO&ano=ultimo', 'saude', 'saude')).ano, 'ultimo');
  for (const destino of ['financas', 'trabalho', 'clima', 'munic'] as const) {
    assert.ok(!('ano' in params(buscaEntreAreas('?uf=GO&ano=ultimo', 'saude', destino))));
  }
});

test('ao trocar de painel, o ano pedido prevalece sobre a edição exibida por falta de dados', () => {
  const saneamento = '?uf=GO&cod=5208707&ano=2024&ano_pedido=2026';
  const educacao = '?uf=GO&cod=5208707&ano=2025&ano_pedido=2026';
  const anoPedido = { uf: 'GO', cod: '5208707', ano: '2026' };
  assert.deepEqual(params(buscaEntreAreas(saneamento, 'saneamento', 'raiox')), anoPedido);
  assert.deepEqual(params(buscaEntreAreas(saneamento, 'saneamento', 'educacao')), anoPedido);
  assert.deepEqual(params(buscaEntreAreas(educacao, 'educacao', 'raiox')), anoPedido);
  assert.deepEqual(params(buscaEntreAreas(saneamento, 'saneamento', 'munic')), { uf: 'GO', cod: '5208707' });
  assert.equal(params(buscaEntreAreas('?ano=2024&ano_pedido=inválido', 'saneamento', 'raiox')).ano, '2024');
});

test('as áreas preservam seus filtros próprios sem importar escolhas de outras páginas', () => {
  assert.deepEqual(params(buscaEntreAreas('?pesq=munic&uf=DF&cod=5300108&ano=2024&var=x', 'munic', 'munic')), { pesq: 'munic', uf: 'DF', cod: '5300108', ano: '2024' });
  assert.deepEqual(params(buscaEntreAreas('?uf=GO&cod=5208707&ano=2024&variavel=temperatura&grupo=x', 'clima', 'clima')), { uf: 'GO', cod: '5208707', ano: '2024', variavel: 'temperatura' });
  assert.deepEqual(params(buscaEntreAreas('?uf=PE&ente=2605459&ano=2024&cbo=1234', 'saude', 'trabalho')), { uf: 'PE', cod: '2605459', ano: '2024' });
});

test('território desconhecido chega à validação do destino, sem ser descartado', () => {
  assert.deepEqual(params(buscaEntreAreas('?cod=9999999&uf=XX&ano=banana', 'clima', 'saude')), { uf: 'XX', cod: '9999999' });
  assert.deepEqual(params(buscaEntreAreas('?ente=5299999&uf=SP', 'financas', 'clima')), { uf: 'SP', cod: '5299999' });
  assert.deepEqual(params(buscaEntreAreas('?cod=abc&uf=GO', 'clima', 'saude')), { uf: 'GO', cod: 'abc' });
});

test('atalhos antigos da IA preservam conversa e pedido de recorte', () => {
  assert.deepEqual(params(buscaIaLegada('?conversa=abc&ente=5208707&ano=2024&paineis=saude', 'trabalho')), { conversa: 'abc', cod: '5208707', ano: '2024', paineis: 'trabalho' });
  assert.equal(buscaIaLegada('?conversa=abc'), '?conversa=abc');
});
