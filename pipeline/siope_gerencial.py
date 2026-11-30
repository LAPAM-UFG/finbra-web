"""Alternativa oficial do FNDE para os indicadores anuais; sem dados pessoais.

Usa o CSV do Relatório Gerencial público. Não substitui receitas, despesas,
totais da declaração nem remuneração, que dependem do serviço OData.
"""
import csv
import hashlib
import io
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd
import requests

from assistencia_utils import salvar_json
from atualizacao_artefatos import sha
from atualizacao_fontes import HTTP

PORTAL = 'https://www.fnde.gov.br/siope/relatorio-gerencial/dist/'
API = 'https://www.fnde.gov.br/siope/relatorioGerencialIndicador.do'
CAMPOS = ['COD_ENTE', 'NUM_ANO', 'NUM_PERI', 'COD_INDI', 'COD_EXIB', 'VAL_INDI']
CHAVES = ['ano', 'cod_ibge', 'cod_indicador']


def primaria_disponivel(ano):
    from siope import API as ODATA, periodo
    url = ODATA + '/Dados_Gerais_Siope(Ano_Consulta=@Ano_Consulta,Num_Peri=@Num_Peri,Sig_UF=@Sig_UF)'
    params = {'@Ano_Consulta': ano, '@Num_Peri': periodo(ano), '@Sig_UF': "'GO'",
              '$select': 'TIPO,COD_MUNI,NUM_POPU', '$format': 'json', '$top': 1}
    try:
        r = HTTP.get(url, params=params, timeout=(15, 45))
        r.raise_for_status()
    except requests.RequestException:
        return False
    data = r.json()
    if not isinstance(data.get('value'), list):
        raise ValueError('Contrato OData do SIOPE inesperado')
    return True


def filtro(uf_cod, esfera, anos, ids):
    return dict(sgRegiao=[], codUF=[uf_cod], coMesoregiaoIbge=[], coMicroregiaoIbge=[],
                codMuni=[], codFaixaPopulacao=0, tpPeriodo='B', numAno=sorted(anos),
                numPeri=[6], codGrupIndi=1, indicadores=sorted(ids),
                coEsferaAdm=1 if esfera in ('E', 'D') else 2,
                mediaAritimeticaSimples=False)


def ler_csv(raw):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter=';')
    if reader.fieldnames != CAMPOS:
        raise ValueError('Cabeçalho CSV do SIOPE Gerencial inesperado')
    result=[]
    for r in reader:
        text=r['VAL_INDI'].strip()
        masked=bool(re.fullmatch(r'\*+[0-9.Ee+\-]*',text))
        result.append(dict(codEnte=int(r['COD_ENTE']),numAno=int(r['NUM_ANO']),numPeri=int(r['NUM_PERI']),
                           codIndi=int(r['COD_INDI']),codExib=r['COD_EXIB'],
                           valIndi=float(text)if text and not masked else None,
                           **({'mascarado_na_fonte':text}if masked else {})))
    return result


def normalizar(rows, antigo, entes, uf, esfera, anos):
    """Exige município individual, ano fechado, definição e chave verificáveis."""
    definitions = antigo[antigo.ano.isin(anos) & (antigo.esfera == esfera)]
    defs = {}
    for r in definitions.itertuples(index=False):
        key = (int(r.ano), int(r.cod_indicador))
        definition = (r.codigo, r.grupo, r.indicador)
        if key in defs and defs[key] != definition:
            raise ValueError('Definição SIOPE ambígua no ano/esfera')
        defs[key] = definition
    muni = {int(r.cod_ibge)//10: int(r.cod_ibge) for r in
            entes[(entes.esfera == 'M') & (entes.uf == uf)].itertuples(index=False)}
    uf_cod = next((int(r.cod_ibge) for r in entes[(entes.uf == uf) & entes.esfera.isin(['E', 'D'])].itertuples()), None)
    result = []; seen = set()
    for row in rows:
        ano, ente, ident = row['numAno'], row['codEnte'], row['codIndi']
        if ano not in anos or row['numPeri'] != 6:
            raise ValueError('SIOPE Gerencial: ano ou período anual divergente')
        if esfera == 'M':
            cod = muni.get(ente)
        else:
            cod = ente if ente == uf_cod else None
        if cod is None:
            raise ValueError('SIOPE Gerencial: ente agregado, desconhecido ou de outra UF')
        definition = defs.get((ano, ident))
        if definition is None or row['codExib'] != definition[0]:
            raise ValueError('SIOPE Gerencial: indicador sem definição compatível')
        key = (ano, cod, ident)
        if key in seen:
            raise ValueError('SIOPE Gerencial: chave duplicada')
        seen.add(key)
        value = row['valIndi']
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
            raise ValueError('SIOPE Gerencial: valor inválido')
        result.append(dict(ano=ano, cod_ibge=cod, uf=uf, esfera=esfera, cod_indicador=ident,
                           codigo=definition[0], grupo=definition[1], indicador=definition[2], valor=value))
    return pd.DataFrame(result, columns=antigo.columns).astype(antigo.dtypes.to_dict())


def conciliar(antigo, novo, anos, mascarados=()):
    before = antigo[antigo.ano.isin(anos)]
    for df in (before, novo):
        if df.duplicated(CHAVES).any():
            raise ValueError('SIOPE Gerencial: chave duplicada na conciliação')
    masked={tuple(r[k]for k in CHAVES)for r in mascarados}
    if masked:
        keys=novo[CHAVES].apply(tuple,axis=1)
        if not masked<=set(keys[novo.valor.isna()]):raise ValueError('Prova de máscara incompatível com a resposta')
        novo=novo[~keys.isin(masked)]
        # Valores mascarados não substituem nem apagam a edição anterior.
        old_mask=before[CHAVES].apply(tuple,axis=1).isin(masked)
        preserve_masked=before[old_mask];before=before[~old_mask]
    else:preserve_masked=before.iloc[:0]
    joined = before.merge(novo, on=CHAVES, how='outer', suffixes=('_antes', '_novo'), indicator=True)
    if (joined.valor_antes.notna() & joined.valor_novo.isna()).any():
        raise ValueError('SIOPE Gerencial: resposta perde valores publicados')
    # Conserva inclusive linhas vazias antigas ausentes na nova resposta.
    missing = before.merge(novo[CHAVES], on=CHAVES, how='left', indicator=True)
    preserved = missing.loc[missing._merge == 'left_only', antigo.columns]
    final = pd.concat([antigo[~antigo.ano.isin(anos)], novo, preserved, preserve_masked], ignore_index=True)
    final = final.astype(antigo.dtypes.to_dict()).sort_values(CHAVES).reset_index(drop=True)
    changed = joined.valor_antes.notna() & joined.valor_novo.notna() & ((joined.valor_antes-joined.valor_novo).abs() > 0.005)
    audit = dict(anos=sorted(anos), retificadas=int(changed.sum()),
                 acrescentadas=int((joined._merge == 'right_only').sum()),
                 preenchidas=int((joined.valor_antes.isna() & joined.valor_novo.notna()).sum()), perdas=0,
                 mascarados_preservados=list(mascarados))
    return final, audit


def atualizar_silver(novo, arquivos):
    """Mantém a entrada do gerador OData sincronizada, sem alterar outros detalhamentos."""
    from config import UF_POR_CODIGO
    codigos={uf:cod for cod,uf in UF_POR_CODIGO.items()}
    templates={};old_rows={};sources={}
    for path in arquivos:
        df=pd.read_parquet(path);sources[path]=df
        for row in df.to_dict('records'):
            esfera='D'if row['uf']=='DF'else'E'if row['TIPO']=='Estadual'else'M'
            ident=(int(row['ano']),esfera,int(row['COD_INDI']))
            templates.setdefault(ident,row)
            cod=int(row['COD_MUNI'])if esfera=='M'else codigos[row['uf']]
            old_rows[(int(row['ano']),row['uf'],esfera,cod,int(row['COD_INDI']))]=row
    for path,old in sources.items():
        if old.empty:continue
        ano=int(old.ano.iloc[0]);uf=old.uf.iloc[0];result=[];seen=set()
        for row in novo[(novo.ano==ano)&(novo.uf==uf)].itertuples(index=False):
            cod=int(row.cod_ibge)//10 if row.esfera=='M'else int(row.cod_ibge)
            key=(ano,uf,row.esfera,cod,int(row.cod_indicador))
            seen.add(key)
            raw=dict(old_rows.get(key)or templates[(ano,row.esfera,int(row.cod_indicador))])
            raw.update(ano=ano,uf=uf,COD_MUNI=cod if row.esfera=='M'else raw['COD_MUNI'])
            raw['VAL_INDI']=format(float(row.valor),'.17g')if pd.notna(row.valor)else None
            result.append(raw)
        # Linhas cruas fora do cadastro não são eliminadas pelo recorte normalizado.
        for raw in old.to_dict('records'):
            esfera='D'if uf=='DF'else'E'if raw['TIPO']=='Estadual'else'M'
            cod=int(raw['COD_MUNI'])if esfera=='M'else codigos[uf]
            if (ano,uf,esfera,cod,int(raw['COD_INDI']))not in seen:result.append(raw)
        df=pd.DataFrame(result,columns=old.columns).astype(old.dtypes.to_dict())
        df.to_parquet(path,index=False,compression='zstd')
    return len(sources)


def sincronizar_silver(ctx,novo,anos):
    from automacao_nucleo import fixar_silver
    fixar_silver(ctx,tuple(f'silver/siope/indicadores/ano={ano}/'for ano in anos))
    files=[p for ano in anos for p in(ctx.base/f'silver/siope/indicadores/ano={ano}').glob('*.parquet')]
    if len(files)!=27*len(anos):raise ValueError('SIOPE: entradas anuais silver incompletas')
    return atualizar_silver(novo,files)


def atualizar(ctx, anos, obter=None):
    """A fonte alternativa atualiza somente a tabela de indicadores anuais."""
    from automacao_temas import guardar
    from config import UF_POR_CODIGO
    antigo = pd.read_parquet(ctx.base/'gold/siope/indicadores.parquet')
    entes = pd.read_parquet(ctx.base/'silver/entes.parquet')
    # O mesmo ID numérico pode ter outro significado nas esferas estadual e municipal.
    ids = {esfera:sorted(map(int,group.cod_indicador.unique()))for esfera,group in
           antigo[antigo.ano.isin(anos)].groupby('esfera')}
    codigos = {uf: int(cod) for cod, uf in UF_POR_CODIGO.items()}
    tasks = sorted(antigo[antigo.ano.isin(anos)].groupby(['uf', 'esfera']).groups)
    names = []; evidence = []; frames = []; mascarados = []

    def coletar(task):
        uf, esfera = task; body = filtro(codigos[uf], esfera, anos, ids[esfera])
        name = f'gerencial_{uf}_{esfera}.csv';path = ctx.fontes/name
        if obter:
            raw = obter(uf, esfera, body)
        else:
            for attempt in range(3):
                try:
                    r = HTTP.post(API, params={'metodo': 'relatorio-csv'}, json=body, timeout=(30, 180))
                    r.raise_for_status();raw=r.content;break
                except requests.RequestException:
                    if attempt==2:raise
                    time.sleep(2*(attempt+1))
        rows=ler_csv(raw);normalized=normalizar(rows, antigo, entes, uf, esfera, anos)
        masks=[dict(**{k:int(normalized.iloc[i][k])for k in CHAVES},texto_fonte=row['mascarado_na_fonte'])
               for i,row in enumerate(rows)if row.get('mascarado_na_fonte')]
        path.write_bytes(raw)
        ref = dict(arquivo=name, url=API+'?metodo=relatorio-csv', parametros=body,
                   bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        return normalized, ref, masks

    with ThreadPoolExecutor(max_workers=2) as pool:
        for normalized, ref, masks in pool.map(coletar, tasks):
            evidence.append(ref); names.append(ref['arquivo'])
            mascarados.extend(masks)
            print('SIOPE Gerencial '+ref['arquivo']+': '+str(len(normalized))+' linhas', flush=True)
            frames.append(normalized)
    if not tasks:raise ValueError('SIOPE Gerencial sem recortes publicados para revalidar')
    novo, audit = conciliar(antigo, pd.concat(frames, ignore_index=True), anos,mascarados)
    salvar_json(ctx.fontes/'gerencial_fontes.json', evidence); names.append('gerencial_fontes.json')
    data_changed = not novo.equals(antigo.sort_values(CHAVES).reset_index(drop=True))
    changed = ctx.mudou(dict(fontes=evidence), codigo=('siope_gerencial.py','siope.py','saude_educacao.py','educacao_financeiro.py'))or data_changed
    if changed:
        sincronizar_silver(ctx,novo,anos)
        novo.to_parquet(ctx.base/'gold/siope/indicadores.parquet', index=False, compression='zstd')
        manifest = json.loads((ctx.base/'gold/manifesto.json').read_bytes())
        old = manifest['fontes']['siope']; now = datetime.now(timezone.utc).isoformat(timespec='seconds')
        detail = dict(sha256=sha(ctx.base/'gold/siope/indicadores.parquet'), processado_em=now,
                      url=PORTAL, url_api=API, anos=sorted(anos), periodo=6, auditoria=audit,
                      tabelas_preservadas=['despesas','receitas','despesas_funcao','gerais','remuneracao'],
                      tabelas_preservadas_processadas_em=old.get('tabelas_preservadas_processadas_em',old['processado_em']))
        salvar_json(ctx.base/'gold/siope/indicadores_fonte.json', detail)
        ctx.executar('siope_gerencial.py','--atualizar-resumo',data_dir=ctx.base)
        from educacao_financeiro import gerar
        from educacao_redes import incorporar_financeiro
        import shutil
        out=ctx.raiz/'financeiro'; gerar(ctx.base,out)
        school=ctx.raiz/'painel'; target=school/'gold/educacao/manifesto.json'
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ctx.base/'gold/educacao/manifesto.json',target)
        incorporar_financeiro(school,out);ctx.aplicar(school)
    guardar(ctx,names)
    salvar_json(ctx.raiz/'auditoria_gerencial.json',dict(ok=True,mudou=changed,**audit))
    return changed


if __name__ == '__main__':
    import argparse
    import duckdb
    from saude_educacao import gerar_resumo
    from siope import atualizar_manifesto
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--atualizar-resumo',action='store_true',required=True)
    p.parse_args()
    con=duckdb.connect()
    try:
        gerar_resumo(con);atualizar_manifesto(con)
    finally:con.close()
