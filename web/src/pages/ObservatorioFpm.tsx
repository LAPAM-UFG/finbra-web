import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import * as echarts from 'echarts/core';
import { ScatterChart } from 'echarts/charts';
import { useApi, type Linha } from '../api';
import { BarraFiltros, Cobertura, ProvedorDados, useDados, useFiltros } from '../contexto';
import { CartaoGrafico, Grafico, linhas, barras, type Tokens } from '../components/Grafico';
import { Estado, Kpi } from '../components/Kpi';
import { TabelaSerie } from '../components/TabelaSerie';
import { BotoesExportar, useMetadados } from '../components/Exportar';
import { numero, pct, reais, reaisCurto, reaisExato } from '../format';
import { valor, pc, dependencia, classificar, grupoPc, grupoDep } from '../observatorio_fpm';
import '../observatorio_fpm.css';

echarts.use([ScatterChart]);
const ABAS = [
  ['geral','Visão geral'], ['receitas','Arrecadação própria'], ['despesas','Despesas'],
  ['distribuicao','Distribuição e rankings'], ['publicacoes','Publicações'], ['metodologia','Metodologia e dados'],
] as const;
type Aba = typeof ABAS[number][0];
type Serie = {nome:string; valores:(number|null)[]};
const CAMPOS = {
  geral:'fpm,receita_corrente,receita_impostos_taxas',
  receitas:'fpm,receita_impostos_taxas,iptu,iss,itbi',
  despesas:'fpm,despesa_corrente,despesa_pessoal,investimentos,despesa_saude,despesa_educacao',
  distribuicao:'fpm,receita_corrente,receita_impostos_taxas,despesa_corrente',
};
const PARAMS = { pares:'fpm/receita_corrente', pc_alinhado:1 };
const PUBLICACOES = [
  {ano:'2026', tipo:'Artigo · Local Government Studies', titulo:'Intergovernmental transfers and fiscal performance: evidence from Brazil', autores:'Luan Vinicius Bernardelli, Pietro André Telatin Paschoalino, Letícia Xander Russo e Michael Alexander Kortt', texto:'Evidências sobre as relações entre transferências intergovernamentais e desempenho fiscal municipal. Publicação com reconhecimento do apoio do CNPq.', url:'https://doi.org/10.1080/03003930.2026.2655683', produto:true},
  {ano:'2024', tipo:'Trabalho · SemeAd', titulo:'Análise da distribuição do Fundo de Participação dos Municípios (FPM) e sua influência na equidade fiscal no Brasil', autores:'Luan Vinicius Bernardelli e Pietro André Telatin Paschoalino', texto:'Análise da distribuição do FPM e da equidade fiscal dos municípios do interior do Brasil, com reconhecimento do apoio do CNPq.', url:'https://login.semead.com.br/27semead/anais/arquivos/633.pdf', produto:true},
  {ano:'2026', tipo:'Artigo · Cadernos de Finanças Públicas', titulo:'O grau de dependência do Fundo de Participação Municipal e as características socioeconômicas dos municípios do Estado de Minas Gerais, 2013 a 2022', autores:'Maisa Ferreira Nascimento e Luan Vinicius Bernardelli', texto:'Estudo relacionado sobre dependência do FPM e características socioeconômicas dos municípios mineiros.', url:'https://publicacoes.tesouro.gov.br/index.php/cadernos/article/view/295', produto:false},
  {ano:'2025', tipo:'Trabalho · II CIAP/PROFIAP', titulo:'Os efeitos dos dados populacionais do Censo Demográfico de 2022 nas cotas do FPM: uma avaliação dos municípios do interior do Brasil', autores:'Jéssica Cristina Nascimento Oliveira, Luan Bernardelli, Gustavo Henrique Petean, Rodrigo Bombonati de Souza Moraes e Maria Carolina Carvalho Motta', texto:'Estudo relacionado sobre a atualização das informações demográficas no contexto do FPM.', url:'https://www.even3.com.br/anais/ii-ciap-congresso-internacional-de-administracao-publica-da-rede-nacional-profiap-433510/928699-os-efeitos-dos-dados-populacionais-do-censo-demografico-de-2022-nas-cotas-do-fpm--uma-avaliacao-dos-municipios-do/', produto:false},
];
function Publicacoes() {
  return <section><h2>Pesquisa e produção científica</h2><p className="fpm-lead">Publicações e trabalhos relacionados à agenda de pesquisa do LAPAM sobre transferências intergovernamentais e finanças municipais.</p><div className="fpm-publicacoes">{PUBLICACOES.map(p=><article className="cartao fpm-pub" key={p.url}><div className="fpm-pub-meta"><span>{p.ano} · {p.tipo}</span>{p.produto&&<span className="fpm-badge">Apoio CNPq</span>}</div><h3>{p.titulo}</h3><p>{p.autores}</p><p>{p.texto}</p><a href={p.url} target="_blank" rel="noreferrer">Acessar publicação →</a></article>)}</div></section>;
}
function Metodologia() {
  return <section><h2>Metodologia, fontes e utilização dos dados</h2><div className="grade-2">
    <article className="cartao"><h3>Sobre o projeto</h3><p>O Observatório é um produto de divulgação científica do projeto “Os efeitos do Fundo de Participação Municipal sobre as receitas e despesas dos municípios”, desenvolvido no LAPAM/UFG com apoio do CNPq, Chamada CNPq/MCTI nº 10/2023 – Universal, processo 407928/2023-5.</p><p>O objetivo do painel é ampliar o acesso a dados públicos, apoiar a pesquisa e permitir a análise descritiva da relação entre FPM, arrecadação e despesas municipais.</p></article>
    <article className="cartao"><h3>Fontes e atualização</h3><p>Dados anuais das Declarações de Contas Anuais (DCA/FINBRA) do SICONFI/STN, a partir de 2013, conforme disponibilidade da base LAPAM. População informada na declaração fiscal; atualização monetária pelo IPCA (IBGE), em reais de dezembro do ano-base informado nos gráficos.</p><p><a href="https://siconfi.tesouro.gov.br/" target="_blank" rel="noreferrer">SICONFI / Tesouro Nacional →</a> · <a href="/painel/downloads">Base e documentação do LAPAM →</a></p></article>
    <article className="cartao"><h3>Indicadores fiscais</h3><ul><li>FPM: receita bruta realizada declarada no Anexo I-C da DCA, incluindo as parcelas informadas no exercício, antes de deduções.</li><li>Dependência: soma do FPM dividida pela soma da receita corrente bruta, sem intraorçamentárias, somente entre entes com ambos os valores.</li><li>Receita tributária: impostos, taxas e contribuições de melhoria. Não equivale a toda receita própria nem mede diretamente esforço fiscal.</li><li>Despesas: valores empenhados; despesas correntes, pessoal e investimentos conforme classificação orçamentária; saúde e educação por função.</li></ul></article>
    <article className="cartao"><h3>Comparabilidade e limites</h3><ul><li>Per capita: razão entre a soma do valor e a população positiva dos mesmos entes. Ausências não são zeros.</li><li>Agregados e rankings excluem inconsistências confirmadas conforme a política de qualidade da base; valores individuais são os declarados. Cobertura pode variar entre anos e indicadores.</li><li>Faixas populacionais são grupos analíticos, não faixas legais de repasse.</li><li>Associações descritivas não demonstram efeitos causais. Não há simulação de cotas ou coeficientes neste observatório.</li></ul></article>
  </div><p>Os gráficos podem ser exportados em PNG; as tabelas oferecem CSV e Excel, com metadados. Para citar: <strong>LAPAM/UFG. Observatório do FPM. Dados SICONFI/FINBRA, exercício consultado.</strong> Informe a data de acesso e o endereço https://www.lapamdados.com.br/fpm.</p></section>;
}
function SerieGrafico({titulo,desc,anos,series,formato, real=false}: {titulo:string;desc:string;anos:number[];series:Serie[];formato:(v:number|null)=>string;real?:boolean}) {
  return <CartaoGrafico titulo={titulo} desc={desc} tabela={<TabelaSerie nome={titulo} anos={anos} colunas={series.map(s=>({titulo:s.nome,valores:s.valores,formato}))} valoresReais={real} />}>
    <Grafico nome={titulo} descricao={titulo} opcao={linhas(anos,series,formato)} />
  </CartaoGrafico>;
}
function Historico({aba}: {aba:'geral'|'receitas'|'despesas'}) {
  const f=useFiltros(), {meta}=useDados();
  const campos=CAMPOS[aba];
  const params={por:'exercicio',campos,...PARAMS};
  const alvo=useApi<Linha[]>('agregado',{...params,...f.escopo});
  const comp=useApi<Linha[]>(f.escopoComparador?'agregado':null,{...params,...(f.escopoComparador??{})});
  const s=alvo.dados??[], c=comp.dados??[];
  const anos=meta.anos;
  const a=s.find(r=>r.exercicio===f.ano), b=c.find(r=>r.exercicio===f.ano);
  const base='R$ de dez/'+meta.baseIpca;
  const serie=(nome:string, fn:(r:Linha|undefined)=>number|null, dados=s):Serie=>({nome,valores:anos.map(y=>fn(dados.find(r=>r.exercicio===y)))});
  const comparar=(fn:(r:Linha|undefined)=>number|null)=>[serie(f.rotulo,fn),...(f.rotuloComparador&&c.length?[serie(f.rotuloComparador,fn,c)]:[])];
  const pcKpi=(rotulo:string,campo:string)=><Kpi rotulo={rotulo} valor={reaisExato(pc(a,campo))} nota={b?f.rotuloComparador+': '+reaisExato(pc(b,campo)):'R$ correntes por habitante'} />;
  const anoTitulo=<h2>{f.rotulo} <span className="fpm-year">· {f.ano}</span></h2>;
  if(alvo.carregando||alvo.erro||!s.length)return <>{anoTitulo}<Estado carregando={alvo.carregando} erro={alvo.erro} tentarNovamente={alvo.recarregar} vazio={!alvo.carregando&&!alvo.erro}/></>;
  return <>
    {anoTitulo}
    {f.alvo&&valor(a?.fpm)===null&&<p className="aviso">O FPM não consta entre os valores disponíveis para este município neste exercício. A ausência não é tratada como zero.</p>}
    {aba!=='despesas'?<Cobertura dominio="receita"/>:<Cobertura dominio="despesa"/>}
    {aba==='geral'&&<>
      <div className="kpis">
        <Kpi rotulo="FPM bruto" valor={reais(valor(a?.fpm))} nota={numero(valor(a?.entes_fpm))+' ente(s) com valor'} />
        {pcKpi('FPM por habitante','fpm')}
        <Kpi rotulo="Dependência do FPM" valor={pct(dependencia(a))} nota={b?f.rotuloComparador+': '+pct(dependencia(b)):'FPM ÷ receita corrente bruta'}/>
        {pcKpi('Receita tributária por habitante','receita_impostos_taxas')}
      </div>
      <div className="grade-2">
        <SerieGrafico titulo="Evolução do FPM bruto" desc={'Valores reais · '+base} anos={anos} series={[serie('FPM',r=>valor(r?.fpm_real))]} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="FPM por habitante" desc={'Comparação territorial · '+base+' por habitante'} anos={anos} series={comparar(r=>pc(r,'fpm',true))} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="Dependência do FPM" desc="Participação na receita corrente bruta; interseção de entes com os dois valores" anos={anos} series={comparar(dependencia)} formato={v=>pct(v,1)}/>
        <SerieGrafico titulo="FPM e receita tributária" desc={'Evolução por habitante · '+base+'; conjuntos elegíveis por indicador'} anos={anos} series={[serie('FPM',r=>pc(r,'fpm',true)),serie('Receita tributária',r=>pc(r,'receita_impostos_taxas',true))]} formato={reaisCurtoN} real/>
      </div>
    </>}
    {aba==='receitas'&&<>
      <p className="fpm-lead">Impostos, taxas e contribuições de melhoria. Compare a arrecadação tributária municipal e as transferências do FPM.</p>
      <div className="kpis"><Kpi rotulo="Receita tributária" valor={reais(valor(a?.receita_impostos_taxas))}/>{pcKpi('Receita tributária por habitante','receita_impostos_taxas')}{pcKpi('ISS por habitante','iss')}{pcKpi('IPTU por habitante','iptu')}</div>
      <div className="grade-2">
        <SerieGrafico titulo="Receita tributária e FPM" desc={'Valores reais por habitante · '+base+'; não indica causalidade'} anos={anos} series={[serie('Receita tributária',r=>pc(r,'receita_impostos_taxas',true)),serie('FPM',r=>pc(r,'fpm',true))]} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="Arrecadação tributária por habitante" desc={'Comparação territorial · '+base} anos={anos} series={comparar(r=>pc(r,'receita_impostos_taxas',true))} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="IPTU, ISS e ITBI" desc={'Por habitante · '+base} anos={anos} series={['iptu','iss','itbi'].map(k=>serie(k.toUpperCase(),r=>pc(r,k,true)))} formato={reaisCurtoN} real/>
      </div>
    </>}
    {aba==='despesas'&&<>
      <p className="fpm-lead">Despesas empenhadas segundo a DCA. Comparações descritivas, não estimativas do efeito do FPM.</p>
      <div className="kpis">{pcKpi('Despesa corrente por habitante','despesa_corrente')}{pcKpi('Pessoal por habitante','despesa_pessoal')}{pcKpi('Investimento por habitante','investimentos')}{pcKpi('FPM por habitante','fpm')}</div>
      <div className="grade-2">
        <SerieGrafico titulo="FPM e despesa corrente" desc={'Valores reais por habitante · '+base+'; conjuntos elegíveis por indicador'} anos={anos} series={[serie('FPM',r=>pc(r,'fpm',true)),serie('Despesa corrente',r=>pc(r,'despesa_corrente',true))]} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="Despesa corrente por habitante" desc={'Comparação territorial · '+base} anos={anos} series={comparar(r=>pc(r,'despesa_corrente',true))} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="Pessoal e investimentos" desc={'Valores reais por habitante · '+base} anos={anos} series={[serie('Pessoal',r=>pc(r,'despesa_pessoal',true)),serie('Investimentos',r=>pc(r,'investimentos',true))]} formato={reaisCurtoN} real/>
        <SerieGrafico titulo="Saúde e educação" desc={'Despesas por função · '+base+' por habitante'} anos={anos} series={[serie('Saúde',r=>pc(r,'despesa_saude',true)),serie('Educação',r=>pc(r,'despesa_educacao',true))]} formato={reaisCurtoN} real/>
      </div>
    </>}
    {comp.erro&&<p className="nota-base">Comparador indisponível nesta consulta. Os dados do recorte selecionado permanecem disponíveis.</p>}
    <p className="nota-base">Fonte: SICONFI/FINBRA · IPCA/IBGE · população declarada na DCA. Base processada em {meta.geradoEm.slice(0,10)}. A cobertura pode variar ao longo da série; ausências não são zeros.</p>
  </>;
}
const reaisCurtoN=(v:number|null)=>v===null?'—':reaisCurto(v);
type Faixa={grupo:number;faixa:string};
function Distribuicao(){
  const f=useFiltros(), meta=useMetadados();
  const uf=f.ente?.uf??f.uf;
  const r=useApi<Linha[]>('agregado',{por:'cod_ibge,faixa_grupo',ano:f.ano,uf:uf??undefined,esfera:'M',tratamento:f.tratamento,campos:CAMPOS.distribuicao,...PARAMS});
  const faixas=useApi<Faixa[]>('faixas');
  const rows=r.dados??[];
  const [modo,setModo]=useState<'pc'|'dep'>('pc');
  const [relacao,setRelacao]=useState<'receita_impostos_taxas'|'despesa_corrente'>('receita_impostos_taxas');
  const indicador=modo==='pc'?(x:Linha)=>pc(x,'fpm'):dependencia;
  const ranking=useMemo(()=>classificar(rows,indicador),[rows,modo]); // eslint-disable-line react-hooks/exhaustive-deps
  const escolhido=rows.find(x=>x.cod_ibge===f.ente?.cod_ibge);
  const pos=ranking.find(x=>x.r.cod_ibge===f.ente?.cod_ibge);
  const pares=rows.filter(x=>escolhido&&escolhido.faixa_grupo!=null&&x.faixa_grupo===escolhido.faixa_grupo&&x.cod_ibge!==escolhido.cod_ibge);
  const grupos=(faixas.dados??[]).map(x=>({nome:x.faixa, r:rows.filter(y=>y.faixa_grupo===x.grupo)})).filter(x=>x.r.length);
  const ponto=(x:Linha)=>{const a=pc(x,'fpm'), b=pc(x,relacao);return a!==null&&b!==null?[a,b,String(x.nome)+' ('+x.uf_ente+')']:null;};
  const pontos=rows.map(ponto).filter(x=>x!==null);
  const destaque=escolhido?ponto(escolhido):null;
  const yNome=relacao==='receita_impostos_taxas'?'Receita tributária':'Despesa corrente';
  const grafico=(t:Tokens)=>({
    grid:{left:12,right:20,top:20,bottom:45,containLabel:true},
    tooltip:{trigger:'item',confine:true,renderMode:'richText',formatter:(p:any)=>String(p.value[2])+'\nFPM: '+reaisExato(p.value[0])+'\n'+yNome+': '+reaisExato(p.value[1])},
    xAxis:{type:'value',name:'FPM por habitante',nameLocation:'middle',nameGap:30,nameTextStyle:{color:t.tinta2},axisLabel:{color:t.tinta3,formatter:reaisCurto},splitLine:{lineStyle:{color:t.grade}}},
    yAxis:{type:'value',axisLabel:{color:t.tinta3,formatter:reaisCurto},splitLine:{lineStyle:{color:t.grade}}},
    series:[{type:'scatter',name:'Municípios',data:pontos,symbolSize:6,itemStyle:{color:t.series[0],opacity:.55}},...(destaque?[{type:'scatter',name:'Município selecionado',data:[destaque],symbolSize:13,itemStyle:{color:t.series[2],borderColor:t.tinta,borderWidth:2}}]:[])],
  });
  return <><h2>Distribuição territorial <span className="fpm-year">· {uf??'Brasil'} · {f.ano}</span></h2><p className="fpm-lead">O município selecionado é destacado; a distribuição considera todos os municípios da UF (ou do Brasil, quando não há UF selecionada). Faixas são grupos analíticos, não cotas legais.</p>
    <Estado carregando={r.carregando} erro={r.erro} tentarNovamente={r.recarregar} vazio={!r.carregando&&!r.erro&&!rows.length}/>
    {rows.length>0&&<>
      {escolhido&&<div className="kpis"><Kpi rotulo={String(escolhido.nome)+' · FPM/hab.'} valor={reaisExato(pc(escolhido,'fpm'))}/><Kpi rotulo="Municípios de porte semelhante" valor={reaisExato(grupoPc(pares,'fpm'))} nota={numero(pares.filter(x=>pc(x,'fpm')!==null).length)+' pares com dados, excluído o município'}/><Kpi rotulo="Dependência · pares" valor={pct(grupoDep(pares))}/></div>}
      <div className="grade-2">
        <CartaoGrafico titulo="FPM por faixa populacional" desc="R$ correntes por habitante · razão de somas" tabela={<TabelaSerie nome="fpm_faixas" primeiraColuna="Faixa populacional" anos={grupos.map(g=>g.nome)} colunas={[{titulo:'FPM por habitante',valores:grupos.map(g=>grupoPc(g.r,'fpm')),formato:reaisExato},{titulo:'Dependência',valores:grupos.map(g=>grupoDep(g.r)),formato:pct},{titulo:'Municípios com FPM/hab.',valores:grupos.map(g=>g.r.filter(x=>pc(x,'fpm')!==null).length),formato:numero}]} />}>
          <Estado carregando={faixas.carregando} erro={faixas.erro} tentarNovamente={faixas.recarregar}/>{grupos.length>0&&<Grafico nome="fpm_faixas" opcao={barras(grupos.map(g=>g.nome),grupos.map(g=>grupoPc(g.r,'fpm')),reaisCurto,true)} altura={Math.max(300,grupos.length*24+30)}/>}
        </CartaoGrafico>
        <CartaoGrafico titulo={'FPM e '+yNome.toLowerCase()+' por habitante'} desc={numero(pontos.length)+' municípios com ambos os indicadores · associação descritiva, não causal.'} tabela={<TabelaSerie nome="fpm_distribuicao" primeiraColuna="Município" anos={pontos.map(p=>String(p[2]))} colunas={[{titulo:'FPM por habitante',valores:pontos.map(p=>Number(p[0])),formato:reaisExato},{titulo:yNome+' por habitante',valores:pontos.map(p=>Number(p[1])),formato:reaisExato}]}/>}>
          <label className="fpm-select">Comparar FPM com <select value={relacao} onChange={e=>setRelacao(e.target.value as typeof relacao)}><option value="receita_impostos_taxas">Receita tributária</option><option value="despesa_corrente">Despesa corrente</option></select></label>
          <Grafico nome="fpm_relacao" opcao={grafico} altura={350}/>
        </CartaoGrafico>
      </div>
      <section className="cartao"><div className="cabeca-cartao"><div><h3>Ranking municipal</h3><p className="desc">{numero(ranking.length)} municípios elegíveis no recorte. Empates compartilham a posição.</p></div><BotoesExportar nome="ranking_fpm" obter={()=>({colunas:['Posição','Código IBGE','Município','UF','FPM por habitante (R$)','Dependência (%)'],linhas:ranking.map(x=>[x.pos,x.r.cod_ibge,x.r.nome,x.r.uf_ente,pc(x.r,'fpm'),dependencia(x.r)===null?null:dependencia(x.r)!*100]),metadados:meta([['Recorte do ranking',uf??'Brasil'],['Ordenação',modo==='pc'?'FPM por habitante':'Dependência do FPM']])})}/></div>
      <label className="fpm-select">Classificar por <select value={modo} onChange={e=>setModo(e.target.value as typeof modo)}><option value="pc">FPM por habitante</option><option value="dep">Dependência do FPM</option></select></label>
      {pos&&<p><strong>{pos.r.nome}: {pos.pos}º de {ranking.length}</strong></p>}{escolhido&&!pos&&<p>Município sem dados elegíveis para este indicador no ranking.</p>}
      <div className="rolagem"><table><thead><tr><th>Posição</th><th>Município</th><th>UF</th><th>FPM/hab.</th><th>Dependência</th></tr></thead><tbody>{[...ranking.slice(0,20),...(pos&&ranking.indexOf(pos)>=20?[pos]:[])].map(x=><tr className={x===pos?'fpm-destaque':''} key={String(x.r.cod_ibge)}><td>{x.pos}</td><td>{x.r.nome}</td><td>{x.r.uf_ente}</td><td>{reaisExato(pc(x.r,'fpm'))}</td><td>{pct(dependencia(x.r))}</td></tr>)}</tbody></table></div><p className="nota-base">20 primeiras posições e município selecionado, se elegível. Exporte o ranking completo em CSV ou Excel.</p></section>
    </>}
  </>;
}
function FiltrosDados({aba}:{aba:'geral'|'receitas'|'despesas'|'distribuicao'}){
  const f=useFiltros();
  const invalido=f.uf==='DF'||(f.alvo&&f.alvo.esfera!=='M');
  return <><section className="cartao fpm-filtros"><h2>Selecione o território e o exercício</h2><BarraFiltros somenteMunicipios semEnte={aba==='distribuicao'?'Na distribuição, o município é destacado no recorte de sua UF.':undefined}/>{invalido&&<p className="aviso">Este observatório abrange municípios, não governos estaduais ou o Distrito Federal. <button className="botao-leve" onClick={()=>f.definir({uf:null,ente:null})}>Ver Brasil</button></p>}</section>{!invalido&&(aba==='distribuicao'?<Distribuicao/>:<Historico aba={aba}/>)}</>;
}
export default function ObservatorioFpm(){
  const [busca,setBusca]=useSearchParams();
  const aba=ABAS.find(a=>a[0]===busca.get('secao'))?.[0]??'geral';
  useEffect(()=>{document.title='Observatório do FPM · LAPAM';},[]);
  const escolher=(x:Aba)=>{const p=new URLSearchParams(busca);if(x==='geral')p.delete('secao');else p.set('secao',x);setBusca(p);};
  return <div className="fpm-portal">
    <header className="fpm-header"><div className="fpm-width fpm-header-inner"><a className="fpm-brand" href="https://lapam.goias.ufg.br/"><img src="/logo_lapam.png" alt="LAPAM"/><span>LAPAM <small>Universidade Federal de Goiás</small></span></a><a className="fpm-geral" href="/painel">Painel geral de dados →</a></div></header>
    <div className="fpm-hero"><div className="fpm-width"><div className="fpm-eyebrow">PESQUISA APLICADA · FINANÇAS PÚBLICAS MUNICIPAIS</div><h1>Observatório do FPM</h1><p>Fundo de Participação dos Municípios</p><div className="fpm-hero-info">Explore as transferências federais, a arrecadação tributária e as despesas municipais, com dados oficiais e produção científica do LAPAM.</div></div></div>
    <nav className="fpm-nav" aria-label="Seções do observatório"><div className="fpm-width">{ABAS.map(([id,nome])=><button key={id} aria-current={id===aba?'page':undefined} onClick={()=>escolher(id)}>{nome}</button>)}</div></nav>
    <main className="fpm-width fpm-conteudo">{aba==='publicacoes'?<Publicacoes/>:aba==='metodologia'?<Metodologia/>:<ProvedorDados><FiltrosDados aba={aba}/></ProvedorDados>}</main>
    <footer className="fpm-footer"><div className="fpm-width"><strong>LAPAM · Universidade Federal de Goiás</strong><p>Observatório do FPM · dados públicos para pesquisa, ensino e gestão municipal.</p><a href="https://lapam.goias.ufg.br/">Site institucional</a> · <a href="/painel">Painel geral</a> · <a href="/fpm?secao=metodologia">Metodologia e fontes</a><p className="fpm-grant"><strong>Financiamento:</strong> CNPq · Chamada CNPq/MCTI nº 10/2023 – Universal · Processo 407928/2023-5</p></div></footer>
  </div>;
}
