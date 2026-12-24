import { caminhoPainel } from '../../../shared/dominio_site.mjs';
import { buscarDados as fetch } from '../buscar_dados';
import { useLocation, useSearchParams } from 'react-router-dom';
import { REDES_EDUCACAO, type RedeEducacao } from '../educacao_rede';
import { startTransition, useCallback, useDeferredValue, useEffect, useId, useMemo, useOptimistic, useState, type MouseEventHandler, type ReactNode } from 'react';
import '../downloads.css';
import {
  nomeArquivoDownload, nomeBaseIntegrada, textoCatalogoDownload, arquivoDoRecorte, ordenarDetalhados, validarCatalogo, validarPrevia, COD_BRASILIA, COD_NORONHA, faixaAnos, filtrarArquivos, filtrarDicionario, indexarDicionario, lerSelecaoDownload, POR_PAGINA, tamanho, urlArquivo, validarDicionario, validarManifesto,
  type PreviaDl, type ArquivoDl, type EntradaDic, type Formato, type IndiceDic, type ManifestoDl,
} from '../downloads';
import { Estado } from '../components/Kpi';
import { numero } from '../format';
import { idioma, local, t, useIdioma } from '../idioma';
import { nomeDaUf } from '../ufs';
import { BASE_DADOS } from '../manifesto';

const URL_MANIFESTO = `${BASE_DADOS}gold/downloads/manifesto.json`;

/** Busca um JSON só quando `ativo`; "recarregar" repete (Tentar de novo). Nada aqui usa o motor de consultas. */
function useJson<T>(url: string, ativo: boolean, ler: (bruto: unknown) => T) {
  const [estado, setEstado] = useState<{ url?: string; dados?: T; erro?: string }>({});
  const [tentativa, setTentativa] = useState(0);
  useEffect(() => {
    if (!ativo) return;
    const ctl = new AbortController();
    setEstado({ url });
    fetch(url, { signal: ctl.signal, cache: 'no-cache' })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((bruto) => { if (!ctl.signal.aborted) setEstado({ url, dados: ler(bruto) }); })
      .catch((e: unknown) => {
        if (!ctl.signal.aborted) setEstado({ url, erro: e instanceof Error ? e.message : String(e) });
      });
    return () => ctl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, ativo, tentativa]);
  const recarregar = useCallback(() => setTentativa((n) => n + 1), []);
  const atual = estado.url === url ? estado : {};
  return { ...atual, carregando: ativo && !atual.dados && !atual.erro, recarregar };
}

const pick = (pt: string, en: string) => (idioma() === 'en' && en ? en : pt);

const FORMATO: Record<Formato, { nome: () => string; dica: () => string }> = {
  rds: { nome: () => 'R (.rds)', dica: () => t('Formato nativo do R', 'Native R format') },
  dta: { nome: () => 'Stata (.dta)', dica: () => t('Formato do Stata com rótulos de variáveis', 'Stata format with variable labels') },
  'csv.zip': { nome: () => t('CSV compactado (.zip)', 'Compressed CSV (.zip)'), dica: () => t('Arquivo CSV em UTF-8 dentro de um ZIP', 'UTF-8 CSV file in a ZIP archive') },
  parquet: { nome: () => 'Parquet (.parquet)', dica: () => t('Formato colunar para análise de dados', 'Columnar format for data analysis') },
  xlsx: { nome: () => t('Planilha (.xlsx)', 'Spreadsheet (.xlsx)'), dica: () => t('Planilha no formato Office Open XML', 'Office Open XML spreadsheet') },
  zip: { nome: () => 'ZIP', dica: () => t('Pacote compactado', 'Compressed package') },
  json: { nome: () => 'JSON', dica: () => t('Para programas e buscas', 'For programs and search') },
  txt: { nome: () => t('Texto (.txt)', 'Text (.txt)'), dica: () => t('Documento de texto', 'Text document') },
  do: { nome: () => 'Stata (.do)', dica: () => t('Exemplo de comandos para usar após abrir o .dta', 'Example commands to use after opening the .dta') },
};

const rotuloUf = (uf: string) => (uf === 'DF' ? `DF · ${t('Brasília', 'Brasília')} (${COD_BRASILIA})` : `${nomeDaUf(uf)} (${uf})`);

function Ico({ nome }: { nome: 'baixar' | 'busca' }) {
  return (
    <svg className="dl-ico" viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {nome === 'baixar' ? <path d="M10 3v9m0 0-3.5-3.5M10 12l3.5-3.5M4 16h12" /> : <path d="M9 15a6 6 0 1 0 0-12 6 6 0 0 0 0 12Zm7 2-3.2-3.2" />}
    </svg>
  );
}

function Arquivo({ a, base, destaque = false, aoBaixar }: {
  a: ArquivoDl; base: string; destaque?: boolean; aoBaixar?: MouseEventHandler<HTMLAnchorElement>;
}) {
  const href = urlArquivo(a.caminho, base);
  const f = FORMATO[a.formato];
  const nome = nomeArquivoDownload(a,idioma()==='en');
  const descricao = nomeArquivoDownload({ area: a.area, nome: a.descricao, nome_en: a.descricao_en }, idioma() === 'en');
  const anos = faixaAnos(a);
  const tam = tamanho(a.bytes, local());
  return (
    <li className={`dl-arq${destaque ? ' dl-arq-destaque' : ''}`}>
      <div className="dl-arq-texto">
        <h3>{nome}</h3>
        {descricao && descricao !== nome && <p className="dl-arq-desc">{descricao}</p>}
        <dl className="dl-arq-meta">
          {['painel', 'area', 'detalhado', 'pacote'].includes(a.tipo) && <div><dt>{t('Abrangência', 'Geographic coverage')}</dt><dd>{a.uf ? rotuloUf(a.uf) : t('Brasil', 'Brazil')}</dd></div>}
          {anos && <div><dt>{t('Período de referência', 'Reference period')}</dt><dd>{anos}</dd></div>}
          <div><dt>{t('Formato', 'Format')}</dt><dd title={f.dica()}>{f.nome()}</dd></div>
          {a.linhas !== null && <div><dt>{t('Registros', 'Rows')}</dt><dd>{numero(a.linhas)}</dd></div>}
          {a.variaveis !== null && <div><dt>{t('Variáveis', 'Variables')}</dt><dd>{numero(a.variaveis)}</dd></div>}
          {typeof a.bytes_extraido === 'number' && <div><dt>{t('Tamanho após extração', 'Uncompressed size')}</dt><dd>{tamanho(a.bytes_extraido, local())}</dd></div>}
        </dl>
      </div>
      {href && (
        <a className="botao dl-baixar" href={href} download onClick={aoBaixar} onAuxClick={aoBaixar} aria-label={`${t('Baixar', 'Download')} ${nome}, ${f.nome()}, ${tam}`}>
          <Ico nome="baixar" />
          <span>{t('Baixar', 'Download')}</span>
          <small>{tam}</small>
        </a>
      )}
    </li>
  );
}

function Lista({ arquivos, base, limite = 12, vazio }: { arquivos: ArquivoDl[]; base: string; limite?: number; vazio?: string }) {
  const [tudo, setTudo] = useState(false);
  const mostrar = tudo ? arquivos : arquivos.slice(0, limite);
  if (!arquivos.length) return vazio ? <p className="dl-vazio">{vazio}</p> : null;
  return (
    <>
      <ul className="dl-lista">{mostrar.map((a) => <Arquivo key={a.id} a={a} base={base} />)}</ul>
      {arquivos.length > limite && (
        <button type="button" className="botao-leve" onClick={() => setTudo(!tudo)}>
          {tudo ? t('Mostrar menos', 'Show fewer') : t(`Mostrar todos os ${arquivos.length}`, `Show all ${arquivos.length}`)}
        </button>
      )}
    </>
  );
}

function Secao({ id, titulo, intro, children }: { id: string; titulo: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <section className="dl-secao" id={id} aria-labelledby={`${id}-t`}>
      <h2 id={`${id}-t`}>{titulo}</h2>
      {intro && <p className="dl-intro">{intro}</p>}
      {children}
    </section>
  );
}

function Previa({ arquivo, pedido }: { arquivo: ArquivoDl; pedido: number }) {
  const [aberta, setAberta] = useState(false);
  useEffect(() => { if (pedido > 0) setAberta(true); }, [pedido]);
  const [variavel, setVariavel] = useState('');
  const id = useId();
  const url = arquivo.previa ? urlArquivo(arquivo.previa.caminho, BASE_DADOS) ?? '' : '';
  const ler = useCallback((b: unknown) => validarPrevia(b, arquivo), [arquivo]);
  const dados = useJson<PreviaDl>(url, aberta && !!url, ler);
  const colunas = dados.dados?.colunas.filter((c) => !['cod_ibge','municipio','uf','regiao','tipo_territorio','ano'].includes(c.variavel)) ?? [];
  const coluna = colunas.find((c) => c.variavel === variavel) ?? colunas[0];
  const valor = (v: string | number | boolean | null | undefined) => {
    if (v === null || v === undefined) return t('Sem dado', 'Missing');
    if (typeof v === 'boolean') return v ? t('Sim','Yes') : t('Não','No');
    if (typeof v !== 'number') return v;
    return new Intl.NumberFormat(local(), v !== 0 && Math.abs(v) < 0.001 ? {notation:'scientific',maximumSignificantDigits:4} : {maximumFractionDigits:3}).format(v);
  };
  if (!url) return null;
  return <details className="dl-previa" open={aberta} onToggle={(e) => setAberta(e.currentTarget.open)}>
    <summary>{t('Prévia e cobertura dos dados', 'Preview and data coverage')}</summary>
    {dados.carregando && <p role="status">{t('Carregando uma pequena amostra…', 'Loading a small sample…')}</p>}
    {dados.erro && <Estado erro={dados.erro} mensagem={t('A prévia não carregou. O arquivo para baixar continua disponível.', 'Preview unavailable. The download remains available.')} tentarNovamente={dados.recarregar} />}
    {dados.dados && coluna && <>
      <p className="dl-intro">{t('Até cinco linhas reais de um município do arquivo escolhido. Os vazios foram preservados. Escolha uma variável para ver a unidade e a cobertura no arquivo inteiro.', 'Up to five actual rows from one municipality in the selected file. Missing values are preserved. Choose a variable to see its unit and coverage across the full file.')}</p>
      <div className="dl-campo"><label htmlFor={id}>{t('Variável da prévia', 'Preview variable')}</label><select id={id} value={coluna.variavel} onChange={(e) => setVariavel(e.target.value)}>{colunas.map((c) => <option key={c.variavel} value={c.variavel}>{c.nome} · {c.variavel}</option>)}</select></div>
      <p className="dl-cobertura"><strong>{coluna.nome}</strong><br />{coluna.unidade} · {faixaAnos({ano_de:null,ano_ate:null,anos_observados:coluna.anos}) ?? t('Sem valores observados','No observed values')}<br />{t(`${numero(coluna.preenchidas)} de ${numero(dados.dados.linhas_total)} células preenchidas neste arquivo.`, `${numero(coluna.preenchidas)} of ${numero(dados.dados.linhas_total)} cells filled in this file.`)}</p>
      <div className="dl-tabela-wrap"><table className="dl-amostra"><caption>{t('Amostra do recorte selecionado', 'Sample of the selected subset')}</caption><thead><tr><th>{t('Município','Municipality')}</th><th>UF</th><th>{t('Ano','Year')}</th><th>{coluna.nome}</th></tr></thead><tbody>{dados.dados.amostra.map((row,i) => <tr key={i}><th scope="row">{String(row.municipio)}</th><td>{String(row.uf)}</td><td>{String(row.ano)}</td><td>{valor(row[coluna.variavel])}</td></tr>)}</tbody></table></div>
      <p className="dl-ajuda">{t('Decimais são arredondados apenas nesta amostra; o download preserva os valores completos. Células preenchidas não substituem as condições e notas de cada indicador. O arquivo contém todas as linhas e variáveis do recorte.', 'Decimals are rounded only in this sample; downloads preserve full values. Filled cells do not replace each indicator’s status and notes. The file contains every row and variable in the subset.')}</p>
    </>}
  </details>;
}

function Dicionario({ indice, busca, area, m, onTodos, onEscolher }: { indice: IndiceDic; busca: string; area: string; m: ManifestoDl; onTodos: () => void; onEscolher: (area: string) => void }) {
  const [pagina, setPagina] = useState(0);
  const achadas = useMemo(() => filtrarDicionario(indice, busca, area), [indice,busca,area]);
  const paginas = Math.max(1,Math.ceil(achadas.length/POR_PAGINA));
  const atual = Math.min(pagina,paginas-1);
  const nomeArea = (id: string) => id === 'identificacao' ? t('Identificação','Identifiers') : (() => { const a=m.areas.find((a) => a.id===id); return a ? pick(a.nome,a.nome_en) : id; })();
  return <div className="dl-dic">
    <p className="dl-contagem" role="status" aria-live="polite">{t(`${numero(achadas.length)} campos encontrados`, `${numero(achadas.length)} fields found`)}{area && <> · {nomeArea(area)} <button type="button" className="botao-leve" onClick={onTodos}>{t('Ver todos os temas','See all topics')}</button></>}</p>
    {achadas.length === 0 ? <p className="dl-vazio">{t('Nenhuma variável da base principal com essa busca. Confira também os arquivos detalhados abaixo ou tente outra palavra.', 'No main-base variables match this search. Also check the detailed files below or try another word.')}</p> : <ul className="dl-vars">{achadas.slice(atual*POR_PAGINA,(atual+1)*POR_PAGINA).map((e) => <Variavel key={e.variavel} e={e} nomeArea={nomeArea} onEscolher={onEscolher} />)}</ul>}
    {paginas>1 && <nav className="dl-pag" aria-label={t('Páginas do dicionário','Dictionary pages')}><button type="button" className="botao-leve" disabled={atual===0} onClick={() => setPagina(atual-1)}>{t('Anterior','Previous')}</button><span>{t(`Página ${atual+1} de ${paginas}`,`Page ${atual+1} of ${paginas}`)}</span><button type="button" className="botao-leve" disabled={atual>=paginas-1} onClick={() => setPagina(atual+1)}>{t('Próxima','Next')}</button></nav>}
  </div>;
}

function Variavel({ e, nomeArea, onEscolher }: { e: EntradaDic; nomeArea: (id: string) => string; onEscolher: (area: string) => void }) {
  const anos = faixaAnos(e);
  const linhas: [string, string][] = ([
    [t('Descrição', 'Description'), e.descricao], [t('Fonte', 'Source'), e.fonte], [t('Tipo', 'Type'), e.tipo], [t('Regra para o ano', 'Annual rule'), e.regra_anual],
    [t('Tabela', 'Table'), e.tabela], [t('Disponibilidade','Availability'),e.arquivo_principal===false ? t('Arquivo do tema','Topic file') : t('Base principal','Main base')], [t('Observação', 'Note'), e.observacao],
    [t('Nome na fonte ampla', 'Name in the source base'), e.variavel_original && e.variavel_original !== e.variavel ? e.variavel_original : ''],
    [t('Códigos no Stata', 'Stata value labels'), e.stata_rotulos ? Object.entries(e.stata_rotulos).map(([k,v]) => `${k} = ${v}`).join('; ') : ''],
  ] as [string, string][]).filter(([, v]) => v);
  return (
    <li className="dl-var">
      <details>
        <summary>
          <span className="dl-var-nome">{e.nome || e.variavel}</span>
          <code>{e.variavel}</code>
          <span className="dl-var-meta">{[e.area && nomeArea(e.area), e.unidade, anos,e.arquivo_principal===false ? t('Arquivo do tema','Topic file') : ''].filter(Boolean).join(' · ')}</span>
        </summary>
        {linhas.length > 0 && <dl>{linhas.map(([k,v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
        <button type="button" className="botao-leve dl-usar-variavel" onClick={() => onEscolher(e.area)}>{t('Ver arquivo com esta variável', 'See file containing this variable')}</button>
      </details>
    </li>
  );
}

function ApiDados({ uf, area,rede='todas',municipio }: { uf: string; area: string;rede?:RedeEducacao;municipio?:string }) {
  const [mensagem, setMensagem] = useState('');
  const base = `${location.origin}/api/dados/v1`;
  const localEscolhido = uf || 'BR';
  const tema = area || 'todos';
  const redeQuery=area==='educacao'&&rede!=='todas'?'?rede='+rede:'';
  const redeR=redeQuery?`, rede = "${rede}"`:'';
  const stata = `use "${base}/painel/${localEscolhido}/${tema}.dta${redeQuery}", clear${municipio?`\nkeep if cod_ibge == ${municipio}`:''}`;
  const r = `source("${base}/cliente.R")\ndados <- finbra(uf = "${localEscolhido}", tema = "${tema}"${redeR}${municipio?`, municipio = ${municipio}`:''})`;
  const copiar = async (codigo: string) => {
    try { await navigator.clipboard.writeText(codigo); setMensagem(t('Código copiado.', 'Code copied.')); }
    catch { setMensagem(t('Selecione e copie o código abaixo.', 'Select and copy the code below.')); }
  };
  return <Secao id="dl-api" titulo={t('API de dados', 'Data API')}
    intro={t('Acesso programático aos arquivos publicados. Os exemplos em R e Stata seguem o conjunto e o recorte geográfico selecionados.', 'Programmatic access to published files. The R and Stata examples follow the selected dataset and geographic coverage.')}>
    <div className="dl-api-grade">
      <div className="dl-api-exemplo"><h3>Stata</h3><pre><code>{stata}</code></pre><button type="button" className="botao-leve" onClick={() => copiar(stata)}>{t('Copiar código Stata', 'Copy Stata code')}</button>
        <p className="dl-ajuda">{t('O arquivo mantém os rótulos e o painel declarado. A opção clear substitui os dados em memória. Para um período: keep if inrange(ano, 2019, 2024).', 'The file keeps labels and panel settings. The clear option replaces data in memory. For a period: keep if inrange(ano, 2019, 2024).')}</p>
      </div>
      <div className="dl-api-exemplo"><h3>R</h3><pre><code>{r}</code></pre><button type="button" className="botao-leve" onClick={() => copiar(r)}>{t('Copiar código R', 'Copy R code')}</button>
        <p className="dl-ajuda">{t('O cliente usa apenas R base e lê o formato nativo .rds. Também aceita municipio, anos e variaveis; por exemplo, anos = 2019:2024.', 'The client uses only base R and reads native .rds files. It also accepts municipio, anos and variaveis; for example, anos = 2019:2024.')}</p>
      </div>
    </div>
    <p className="dl-ajuda">{t('A API distribui arquivos por unidade da Federação e por tema. A filtragem de ano, município e variável ocorre no programa do usuário. Para reproduzir uma análise, registre a URL imutável e o código de verificação SHA-256 que constam no catálogo.', 'The API distributes files by federative unit and topic. Year, municipality and variable filters are applied in the client. To reproduce an analysis, record the immutable URL and SHA-256 checksum listed in the catalog.')}</p>
    <p className="dl-acoes"><a href={`${base}/catalogo.json?uf=${localEscolhido}&tema=${tema}${redeQuery?'&rede='+rede:''}`} target="_blank" rel="noreferrer">{t('Metadados do recorte (JSON)', 'Selected dataset metadata (JSON)')}</a><a href={`${base}/dicionario.json${area ? '?tema='+area : ''}`} target="_blank" rel="noreferrer">{area ? t('Dicionário do tema (JSON)', 'Thematic data dictionary (JSON)') : t('Dicionário da base integrada (JSON)', 'Integrated dataset dictionary (JSON)')}</a></p>
    <p role="status" aria-live="polite">{mensagem}</p>
  </Secao>;
}

function Guia({ m, metodologia, base }: { m: ManifestoDl; metodologia: ArquivoDl[]; base: number }) {
  const itens: [string, ReactNode][] = [
    ...(m.arquivos.some((a) => a.formato === 'rds') ? [[t('Abrir no R', 'Open in R'), t('Depois de baixar, use dados <- readRDS("arquivo.rds"). Para carregar direto do site, use os comandos da seção Stata / R (API). Nenhum pacote adicional é necessário.', 'After downloading, use dados <- readRDS("file.rds"). To load directly from the site, use the Stata / R (API) section. No extra packages are required.')] as [string, ReactNode]] : []),
    [t('Importação de CSV', 'CSV import'), t(
      'Extraia o arquivo ZIP. Os CSV deste catálogo usam UTF-8 com BOM, ponto e vírgula como separador de campos e vírgula decimal. No Excel, use Dados › De texto/CSV. Em outros programas, configure esses parâmetros de importação.',
      'Extract the ZIP archive. CSV files in this catalog use UTF-8 with BOM, semicolon field separators and decimal commas. In Excel, use Data › From Text/CSV. Configure these import parameters in other software.')],
    ...(m.arquivos.some((a) => a.formato === 'dta') ? [[t('Abrir no Stata', 'Open in Stata'), m.stata?.painel_declarado ? t(
      'Abra o .dta no Stata 14 ou mais recente. Ele traz rótulos das variáveis e categorias; cod_ibge e ano já declaram o painel municipal. Há também um exemplo de comandos .do.',
      'Open the .dta in Stata 14 or later. It includes variable and value labels; cod_ibge and ano already declare the municipal panel. A .do command example is also available.') : t(
      'Abra o .dta no Stata 14 ou mais recente e use xtset cod_ibge ano para declarar o painel. Há também um exemplo de comandos .do.',
      'Open the .dta in Stata 14 or later and use xtset cod_ibge ano to declare the panel. A .do command example is also available.') ] as [string, ReactNode]] : []),
    [t('Parquet: R e Python', 'Parquet: R and Python'), t(
      'Parquet é um formato compacto para programação e estatística. Os nomes e os valores correspondem aos da base para Stata e CSV.',
      'Parquet is a compact format for programming and statistics. Names and values correspond to the Stata and CSV base.')],
    [t('Identificadores', 'Identifiers'), t(
      'O município é identificado pelo código IBGE de 7 dígitos. Use-o, e não o nome, para cruzar com outras bases.',
      'Municipalities are identified by the 7-digit IBGE code. Use it, not the name, to join other datasets.')],
    [t('Células vazias', 'Empty cells'), t(
      'Vazio significa que não há dado naquele município e ano (por exemplo, pesquisas que não ocorreram naquele ano). Nunca é zero.',
      'Empty means there is no data for that municipality and year (for example, surveys not run that year). It is never zero.')],
    [t('Valores em reais', 'Values in reais'), t(
      `Consulte a unidade no dicionário: valores nominais ou reais (R$ de dez/${base}, corrigidos pelo IPCA). Colunas de condição e de mês acompanham os dados.`,
      `Check the dictionary unit: nominal values or real values (Dec/${base} R$, IPCA-adjusted). Data status and month columns accompany the values.`)],
    [t('Dados mensais no ano', 'Monthly data by year'), t(
      'Na assistência social, a coluna sem sufixo guarda o valor do último mês disponível, com mês e condição. _soma_ano acumula os pagamentos e _meses indica quantos meses entraram; menos de 12 é parcial. Pesquisas aparecem só no ano da edição, sem interpolação. Para as demais fontes, consulte a regra anual do dicionário.',
      'For social assistance, the column without a suffix keeps the last available monthly value, with month and status. _soma_ano sums payments and _meses counts observed months; fewer than 12 is partial. Surveys appear only in their edition year, never interpolated. For other sources, check the dictionary annual rule.')],
    [t('Brasília e Noronha', 'Brasília and Noronha'), t(
      `Em DF, a linha é Brasília (${COD_BRASILIA}), que reúne as funções estadual e municipal; não é um estado repetido como município. Fernando de Noronha (${COD_NORONHA}) é distrito de Pernambuco e vem identificado à parte.`,
      `For DF, the row is Brasília (${COD_BRASILIA}), which combines state and municipal functions; it is not a state repeated as a municipality. Fernando de Noronha (${COD_NORONHA}) is a district of Pernambuco and is identified separately.`)],
    [t('Unidade de observação', 'Unit of observation'), t(
      'A base integrada contém um registro por município e ano. Os arquivos detalhados seguem a estrutura da fonte indicada no dicionário.',
      'The integrated dataset contains one record per municipality and year. Detailed files follow the source structure documented in the dictionary.')],
  ];
  return (
    <>
      <ul className="dl-guia">{itens.map(([k, v]) => <li key={k}><h3>{k}</h3><p>{v}</p></li>)}</ul>
      {m.notas.length > 0 && (
        <div className="dl-notas">
          <h3>{t('Notas da edição', 'Edition notes')}</h3>
          <ul lang="pt-BR">{m.notas.map((n) => <li key={n}>{textoCatalogoDownload(n)}</li>)}</ul>
        </div>
      )}
      {metodologia.length > 0 && (
        <ul className="dl-lista">{metodologia.map((a) => <Arquivo key={a.id} a={a} base={BASE_DADOS} />)}</ul>
      )}
    </>
  );
}

function Integridade({ m }: { m: ManifestoDl }) {
  const [aberto, setAberto] = useState(false);
  return (
    <details className="dl-integridade" onToggle={(e) => setAberto((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>{t('Conferir a integridade dos arquivos (SHA-256)', 'Check file integrity (SHA-256)')}</summary>
      {aberto && (
        <ul>
          {m.arquivos.map((a) => <li key={a.id}><span>{nomeArquivoDownload(a,idioma()==='en')} · {FORMATO[a.formato].nome()}{a.uf ? ` · ${a.uf}` : ''}</span><code>{a.sha256}</code></li>)}
          <li><span>{t('Dicionário (JSON)', 'Dictionary (JSON)')}</span><code>{m.dicionario.sha256}</code></li>
        </ul>
      )}
    </details>
  );
}

const rolar = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });

function Conteudo({ m, descartados }: { m: ManifestoDl; descartados: number }) {
  const en=idioma()==='en';
  const { pathname, search } = useLocation();
  const [parametrosDaRota, setParametros] = useSearchParams();
  const [parametros, mostrarParametros] = useOptimistic(parametrosDaRota);
  const { area, uf, rede, formato: fmt, municipio, formatos, ufs, normalizados } = lerSelecaoDownload(m, parametros);
  const buscaAtual = parametros.toString();
  const buscaNormalizada = normalizados.toString();
  const governo=parametros.get('governo')==='1';

  useEffect(() => {
    if (buscaNormalizada === buscaAtual) return;
    // Uma escolha mais recente pode já ter atualizado o endereço.
    if (caminhoPainel(window.location.pathname, window.location.hostname) !== pathname || window.location.search !== search) return;
    setParametros(buscaNormalizada, { replace: true, preventScrollReset: true });
  }, [buscaAtual, buscaNormalizada, pathname, search, setParametros]);

  const mudar = (chave: 'area' | 'uf' | 'rede' | 'formato', valor: string) => {
    const proxima = new URLSearchParams(window.location.search);
    if (valor) proxima.set(chave,valor);
    else proxima.delete(chave);
    const novos = lerSelecaoDownload(m, proxima).normalizados;
    startTransition(() => {
      // O botão acompanha os seletores enquanto o roteador aplica a nova URL à página.
      mostrarParametros(novos);
      setParametros(novos, { preventScrollReset: true });
    });
  };
  const validarDownload: MouseEventHandler<HTMLAnchorElement> = (evento) => {
    const atual = lerSelecaoDownload(m, new URLSearchParams(window.location.search));
    if (caminhoPainel(window.location.pathname, window.location.hostname) !== pathname ||
      atual.area !== area || atual.uf !== uf || atual.rede !== rede || atual.formato !== fmt) {
      evento.preventDefault();
    }
  };
  const [busca,setBusca]=useState(''); const q=useDeferredValue(busca);
  const [dicAberto,setDicAberto]=useState(false); const [dicArea,setDicArea]=useState('');
  const [detalhesAbertos,setDetalhesAbertos]=useState(() => location.hash==='#dl-detalhes');
  const [pedidoPrevia,setPedidoPrevia]=useState({area:'',uf:'',sequencia:0});
  const id=useId(); const r=m.resumo;
  const refUf=uf ? m.recortes_uf?.[uf] : undefined;
  const catalogUrl=refUf ? urlArquivo(refUf.caminho,BASE_DADOS) ?? '' : '';
  const lerCatalogo=useCallback((b: unknown) => validarCatalogo(b,m,uf),[m,uf]);
  const catalogo=useJson<ArquivoDl[]>(catalogUrl,!!catalogUrl,lerCatalogo);
  const arquivos=[...m.arquivos,...(uf ? catalogo.dados ?? [] : [])];
  const escolhido=arquivoDoRecorte(arquivos,area,uf,fmt,rede);
  const lerDic=useCallback((b: unknown) => indexarDicionario(validarDicionario(b)),[]);
  const dic=useJson<IndiceDic>(urlArquivo(m.dicionario.caminho,BASE_DADOS) ?? '',dicAberto || !!q.trim(),lerDic);
  const matches=useMemo(() => dic.dados && q.trim() ? filtrarDicionario(dic.dados,q,'') : [],[dic.dados,q]);
  const areasBusca=new Set(matches.map((e) => e.area));
  const temas=arquivos.filter((a) => a.tipo==='area' && a.uf===(uf || null) && a.formato===fmt && (a.rede??'todas')===(a.area==='educacao'&&area==='educacao'?rede:'todas'));
  const temasF=q.trim() ? temas.filter((a) => areasBusca.has(a.area ?? '') || filtrarArquivos([a],{texto:q,area:'',uf:''},en).length) : temas;
  const detalhes=ordenarDetalhados(filtrarArquivos(m.arquivos.filter((a) => a.tipo==='detalhado'),{texto:q,area:'',uf:''},en));
  const dicionarios=m.arquivos.filter((a) => a.tipo==='dicionario' && a.escopo!=='detalhado').sort((a,b) => ['xlsx','rds','csv.zip','json'].indexOf(a.formato)-['xlsx','rds','csv.zip','json'].indexOf(b.formato));
  const excel=dicionarios.find((a) => a.formato==='xlsx');
  const pacotes=m.arquivos.filter((a) => a.tipo==='pacote');
  const leve=pacotes.filter((a) => a.conteudo===fmt);
  const completos=pacotes.filter((a) => !a.conteudo);
  const metodologia=m.arquivos.filter((a) => a.tipo==='metodologia');
  const mostrarDic=(tema: string) => {setDicArea(tema);setDicAberto(true);setBusca('');requestAnimationFrame(() => rolar('dl-dicionario'));};
  const escolherArea=(tema: string, abrirPrevia=false) => {
    const nova=m.areas.some((a) => a.id===tema) ? tema : '';
    mudar('area',nova);
    if(abrirPrevia)setPedidoPrevia((p) => ({area:nova,uf,sequencia:p.sequencia+1}));
    rolar('dl-base');
  };
  const formatoEdicao = new Intl.DateTimeFormat(local(), { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Sao_Paulo' });
  const edicao = (valor: string) => {
    const instante = Date.parse(valor);
    return Number.isFinite(instante) ? <time title={t('Horário de Brasília','Brasília time')} dateTime={valor}>{formatoEdicao.format(instante)}</time> : '–';
  };
  useEffect(() => {if (/munic|anexo|dca/i.test(q)) setDetalhesAbertos(true);},[q]);
  const grupos=m.areas.map((a) => ({area:a,itens:detalhes.filter((d) => d.area===a.id)})).filter((g) => g.itens.length);
  return <>
    <dl className="dl-edicao">
      <div><dt>{t('Organização','Compiled by')}</dt><dd>LAPAM/UFG</dd></div>
      <div><dt>{t('Edição da base','Dataset release')}</dt><dd>{edicao(m.base_gerado_em)}</dd></div>
      <div><dt>{t('Geração do catálogo','Catalog generation')}</dt><dd>{edicao(m.gerado_em)}</dd></div>
    </dl>
    <nav className="dl-ancoras" aria-label={t('Seções do catálogo','Catalog sections')}>
      {[
        ['dl-base',t('Arquivos','Files')], ['dl-dicionario',t('Dicionário','Dictionary')], ['dl-temas',t('Por tema','By topic')],
        ['dl-api',t('API de dados','Data API')], ['dl-pacotes',t('Pacotes nacionais','National packages')],
        ['dl-guia',t('Documentação','Documentation')], ['dl-detalhes',t('Dados detalhados','Detailed data')],
      ].map(([secao,nome]) => <a key={secao} href={'#'+secao} onClick={secao==='dl-detalhes' ? () => setDetalhesAbertos(true) : undefined}>{nome}</a>)}
    </nav>
    {descartados>0 && <p className="dl-aviso" role="status">{t(`${descartados} arquivo(s) com metadados inválidos ficaram indisponíveis.`,`${descartados} file(s) with invalid metadata are unavailable.`)}</p>}
    {governo&&<p className="dl-aviso" role="note">{t('A seleção por unidade da Federação abrange seus municípios. Os dados de governos estaduais estão nos painéis de Finanças e de Gestão Pública.','A federative-unit selection covers its municipalities. State government data are available in the Finance and Public Management dashboards.')}</p>}
    {municipio&&<p className="dl-aviso" role="note">{t(`O código IBGE ${municipio} identifica o município de origem. Os arquivos disponíveis abrangem ${uf?`os municípios de ${rotuloUf(uf)}`:'o Brasil'}. Os exemplos de R e Stata aplicam o filtro municipal.`,`IBGE code ${municipio} identifies the municipality from which you navigated. Available files cover ${uf?`the municipalities of ${rotuloUf(uf)}`:'Brazil'}. The R and Stata examples apply the municipality filter.`)}</p>}
    <Secao id="dl-base" titulo={t('Seleção de arquivos','File selection')}>
      <div className="dl-escolhas">
        <div className="dl-campo"><label htmlFor={id+'-area'}>{t('Conjunto de dados','Dataset')}</label><select id={id+'-area'} value={area} onChange={e => mudar('area', e.target.value)}><option value="">{nomeBaseIntegrada(en)}</option>{m.areas.map((a) => <option value={a.id} key={a.id}>{pick(a.nome,a.nome_en)}</option>)}</select></div>
        <div className="dl-campo"><label htmlFor={id+'-uf'}>{t('Abrangência geográfica','Geographic coverage')}</label><select id={id+'-uf'} value={uf} onChange={e => mudar('uf',e.target.value)}><option value="">{t('Brasil','Brazil')}</option>{ufs.map((u) => <option key={u} value={u}>{rotuloUf(u)}</option>)}</select></div>
        {area==='educacao' && <div className="dl-campo"><label htmlFor={id+'-rede'}>{t('Rede de ensino','School sector')}</label><select id={id+'-rede'} value={rede} onChange={e => mudar('rede',e.target.value)}>{REDES_EDUCACAO.filter(r=>arquivos.some(a=>a.area==='educacao'&&(a.rede??'todas')===r)).map(r=><option key={r} value={r}>{r==='todas'?t('Todas as redes','All sectors'):t('Rede '+(r==='publica'?'pública':r),({publica:'Public',municipal:'Municipal',estadual:'State',federal:'Federal',privada:'Private'} as Record<string,string>)[r]+' schools')}</option>)}</select></div>}
        <div className="dl-campo"><label htmlFor={id+'-fmt'}>{t('Formato','Format')}</label><select id={id+'-fmt'} value={fmt} onChange={e => mudar('formato',e.target.value)}>{formatos.map(f => <option key={f} value={f}>{FORMATO[f].nome()}</option>)}</select></div>
      </div>
      {escolhido ? <>
        <ul className="dl-lista"><Arquivo a={escolhido} base={BASE_DADOS} destaque aoBaixar={validarDownload} /></ul>
        <div className="dl-acoes"><button type="button" className="botao-leve" onClick={() => mostrarDic(area)}>{t('Consultar dicionário de dados','View data dictionary')}</button><span className="dl-ajuda">{fmt==='csv.zip' ? t('Extraia o ZIP antes de importar o CSV.','Extract the ZIP before importing the CSV.') : FORMATO[fmt].dica()}</span></div>
        <Previa key={escolhido.previa?.caminho ?? escolhido.id} arquivo={escolhido} pedido={pedidoPrevia.area===area && pedidoPrevia.uf===uf ? pedidoPrevia.sequencia : 0} />
        <p className="dl-ajuda">{t('A disponibilidade dos dados varia por fonte, variável e território. Consulte a cobertura na prévia e no dicionário.','Data availability varies by source, variable and territory. Consult the preview and the dictionary for coverage.')}{escolhido.ano_ate===new Date(m.gerado_em).getFullYear() && ` ${t(`Os dados de ${escolhido.ano_ate} podem estar parciais.`, `Data for ${escolhido.ano_ate} may be partial.`)}`}</p>
      </> : area && uf && catalogo.carregando ? <p role="status">{t('Consultando os arquivos disponíveis para esta unidade da Federação…','Checking available files for this federative unit…')}</p> : <p className="dl-aviso">{t('Arquivo indisponível para a seleção atual. Altere o conjunto, a abrangência ou o formato.','No file is available for the current selection. Change the dataset, coverage or format.')} {area && <button type="button" className="botao-leve" onClick={() => mudar('area','')}>{t('Selecionar base integrada','Select the integrated dataset')}</button>}</p>}
      {catalogo.erro && <Estado erro={catalogo.erro} mensagem={t('A lista de temas desta UF não carregou.','This state’s topic list could not load.')} tentarNovamente={catalogo.recarregar} />}
    </Secao>
    {area==='comex'&&<p className="dl-ajuda">{t('Série mensal (município × mês):','Monthly series (municipality × month):')}{' '}<a href={'/api/dados/v1/comex/mensal/'+(uf||'BR')+'.csv'}>{t('CSV para R e Stata','CSV for R and Stata')}</a>{' · '}<a href="/api/dados/v1/comex/dicionario-mensal.csv">{t('Dicionário mensal','Monthly dictionary')}</a></p>}
    <details className="dl-sobre"><summary>{t('Cobertura da base integrada nacional','Coverage of the national integrated dataset')}</summary>
      <ul className="dl-resumo" aria-label={t('Resumo nacional','National summary')}><li><strong>{numero(r.municipios)}</strong><span>{t('municípios e unidades especiais','municipalities and special territories')}</span></li><li><strong>{r.ano_de}–{r.ano_ate}</strong><span>{t('intervalo total de referência','overall reference period')}</span></li><li><strong>{numero(r.variaveis)}</strong><span>{t('indicadores e 6 identificadores','indicators and 6 identifiers')}</span></li><li><strong>{numero(r.linhas)}</strong><span>{t('registros por município e ano','municipality-year records')}</span></li></ul>
    </details>
    <Secao id="dl-dicionario" titulo={t('Dicionário de dados','Data dictionary')} intro={t('Consulte a definição, a unidade, a fonte e a cobertura das variáveis. A busca inclui variáveis da base integrada e dos arquivos temáticos. As descrições das fontes estão em português.','Consult variable definitions, units, sources and coverage. Search includes variables in the integrated dataset and thematic files. Source descriptions are in Portuguese.')}>
      <div className="dl-filtros"><div className="dl-campo dl-campo-larga"><label htmlFor={id+'-busca'}>{t('Buscar indicador ou arquivo','Search indicator or file')}</label><input type="search" id={id+'-busca'} value={busca} placeholder={t('Ex.: mortalidade, salário, PIB, MUNIC 2024','E.g. mortalidade, salário, PIB, MUNIC 2024')} onChange={(e) => {setBusca(e.target.value);setDicArea('');}} /></div>{busca && <button type="button" className="botao-leve" onClick={() => setBusca('')}>{t('Limpar busca','Clear search')}</button>}</div>
      <div className="dl-acoes">{!dicAberto && !q && <button type="button" className="botao-leve" onClick={() => setDicAberto(true)}>{t('Explorar todas as variáveis','Explore all variables')}</button>}{excel && <a className="botao-leve" href={urlArquivo(excel.caminho,BASE_DADOS) ?? undefined} download>{t('Baixar dicionário Excel','Download Excel dictionary')}</a>}</div>
      {(dicAberto || !!q) && <>{dic.carregando && <p role="status">{t('Consultando o dicionário de dados…','Searching the data dictionary…')}</p>}{dic.erro && <Estado erro={dic.erro} mensagem={t('Não foi possível consultar o dicionário de dados.','The data dictionary could not be loaded.')} tentarNovamente={dic.recarregar} />}{dic.dados && <Dicionario key={q+'|'+dicArea} indice={dic.dados} busca={q} area={dicArea} m={m} onTodos={() => setDicArea('')} onEscolher={escolherArea} />}</>}
      <details className="dl-dic-downloads"><summary>{t('Outros formatos do dicionário: R, CSV e JSON','Other dictionary formats: R, CSV and JSON')}</summary><Lista arquivos={dicionarios.filter((a) => a.formato!=='xlsx')} base={BASE_DADOS} /></details>
    </Secao>
    <Secao id="dl-temas" titulo={t('Conjuntos temáticos','Thematic datasets')} intro={uf ? t(`Arquivos dos municípios de ${rotuloUf(uf)} no formato selecionado.`,`Municipal files for ${rotuloUf(uf)} in the selected format.`) : t('Arquivos de abrangência nacional no formato selecionado.','Files with national coverage in the selected format.')}>
      {uf && catalogo.carregando ? <p role="status">{t('Consultando os conjuntos temáticos desta UF…','Loading thematic datasets for this federative unit…')}</p> : temasF.length ? <ul className="dl-lista dl-temas-grade">{temasF.map((a) => <li className="dl-tema" key={a.id}><ul className="dl-lista"><Arquivo a={a} base={BASE_DADOS} /></ul><button className="botao-leve" type="button" onClick={() => mostrarDic(a.area ?? '')}>{t(`Ver ${a.variaveis} variáveis do tema`,`View ${a.variaveis} topic variables`)}</button><button className="botao-leve" type="button" onClick={() => escolherArea(a.area ?? '',true)}>{t('Ver prévia e cobertura','See preview and coverage')}</button></li>)}</ul> : <p className="dl-vazio">{t('Nenhum conjunto temático corresponde à busca e aos filtros atuais.','No thematic datasets match the current search and filters.')}</p>}
    </Secao>
    <Secao id="dl-pacotes" titulo={t('Pacotes nacionais para download','National download packages')} intro={t('Os pacotes reúnem a base integrada nacional, o dicionário de dados e as instruções de uso.','Packages bundle the national integrated dataset, its data dictionary and documentation.')}>
      <Lista arquivos={leve} base={BASE_DADOS} />
      {completos.length>0 && <details className="dl-dic-downloads"><summary>{t('Pacote conjunto: Stata, CSV e Parquet','Combined package: Stata, CSV and Parquet')}</summary><Lista arquivos={completos} base={BASE_DADOS} /></details>}
    </Secao>
    <details id="dl-detalhes" className="dl-avancado" open={detalhesAbertos} onToggle={(e) => setDetalhesAbertos(e.currentTarget.open)}><summary>{t('Arquivos detalhados de abrangência nacional','Detailed files with national coverage')}</summary><p className="dl-intro">{t('Edições da Pesquisa de Informações Básicas Municipais (MUNIC) e da Declaração das Contas Anuais (DCA), a partir de 2013, em CSV e Parquet. A organização é por edição, da mais recente para a mais antiga.','Editions of the Survey of Basic Municipal Information (MUNIC) and the Annual Accounts Declaration (DCA), from 2013 onwards, in CSV and Parquet. Editions are listed from newest to oldest.')}</p>{!grupos.length && <p className="dl-vazio">{t('Nenhum arquivo detalhado corresponde à busca.','No detailed files match this search.')}</p>}{grupos.map((g) => <div className="dl-grupo" key={g.area.id}><h3 className="dl-sub">{pick(g.area.nome,g.area.nome_en)}</h3><Lista arquivos={g.itens} base={BASE_DADOS} limite={q ? 50 : 6} /></div>)}<h3 className="dl-sub">{t('Dicionário dos arquivos detalhados','Detailed file dictionary')}</h3><Lista arquivos={m.arquivos.filter((a) => a.tipo==='dicionario' && a.escopo==='detalhado')} base={BASE_DADOS} /></details>
    <ApiDados uf={uf} area={area} rede={rede} municipio={municipio} />
    <Secao id="dl-guia" titulo={t('Documentação e metodologia','Documentation and methodology')}><Guia m={m} metodologia={metodologia} base={m.base_ipca} /></Secao>
    <Integridade m={{...m,arquivos}} />
  </>;
}

export function Downloads() {
  useIdioma();
  const lido=useCallback((b: unknown) => validarManifesto(b),[]);
  const man=useJson(URL_MANIFESTO,true,lido);
  return <div className="downloads-painel"><h1>{t('Catálogo de dados municipais','Municipal data catalog')}</h1><p className="dl-sub-titulo">{t('Conjuntos de indicadores municipais de fontes oficiais, com arquivos para download, dicionários de dados e acesso por API.','Municipal indicator datasets from official sources, with downloadable files, data dictionaries and API access.')}</p>{man.erro && <Estado erro={man.erro} mensagem={t('Não foi possível carregar o catálogo de dados.','The data catalog could not be loaded.')} tentarNovamente={man.recarregar} />}{man.carregando && <p role="status">{t('Carregando o catálogo de dados…','Loading the data catalog…')}</p>}{man.dados && <Conteudo m={man.dados.manifesto} descartados={man.dados.descartados} />}</div>;
}
