"""Justifica a indisponibilidade municipal de projetos compartilhados do SIGA."""
import json
from pathlib import Path

import pandas as pd

from atualizacao_artefatos import sha


def projetos_compartilhados(base,fontes):
    """Só aceita a potência de projetos, com a mesma fonte fixada pelo painel.

    A ANEEL pode retificar os municípios de uma usina já cadastrada. Quando o
    projeto passa a abranger mais de um município, não existe potência municipal
    atribuível sem rateio. Contagens, outras medidas e ausências sem evidência
    continuam protegidas pela guarda geral.
    """
    base,fontes=Path(base),Path(fontes)
    path=fontes/'energia_normalizada.json';meta=json.loads(path.read_bytes())
    painel=json.loads((base/'gold/energia/manifesto.json').read_bytes());digest=sha(path)
    if meta.get('ok')is not True or painel['origens']['aneel']!=digest:
        raise ValueError('A justificativa SIGA não corresponde à edição do painel')
    for name in ('siga_usinas.parquet','siga_localizacoes.parquet'):
        ref=meta['arquivos'][name];p=fontes/name
        if ref['arquivo']!=name or p.stat().st_size!=ref['bytes']or sha(p)!=ref['sha256']:
            raise ValueError('Insumo SIGA divergente: '+name)
    usinas=pd.read_parquet(fontes/'siga_usinas.parquet')
    locais=pd.read_parquet(fontes/'siga_localizacoes.parquet')
    if usinas.CodCEG.duplicated().any()or locais.duplicated(['CodCEG','cod_ibge']).any():
        raise ValueError('Chaves SIGA duplicadas na justificativa')
    counts=locais.groupby('CodCEG').cod_ibge.nunique()
    if not locais.compartilhada.eq(locais.CodCEG.map(counts).gt(1)).all():
        raise ValueError('Localizações SIGA inconsistentes')
    projetos=locais.merge(usinas.loc[usinas.fase.eq('Construção não iniciada'),['CodCEG']],on='CodCEG',validate='many_to_one')
    totais=projetos.groupby('cod_ibge').size().to_dict()
    compartilhados={int(code):sorted(z.CodCEG.tolist())for code,z in projetos.loc[projetos.compartilhada].groupby('cod_ibge')}
    def justificar(antes,depois,coluna):
        if coluna!='ene_siga_projeto_mw'or antes.get(coluna)is None or depois.get(coluna)is not None or antes.get(coluna+'_cond')not in (0,1)or depois.get(coluna+'_cond')!=2:
            return None
        code=depois.get('cod_ibge');year=depois.get('ano')
        if year!=meta['ano']or code not in compartilhados or depois.get('ene_siga_projeto_n')!=totais[code]:
            return None
        return dict(motivo='Potência municipal indisponível: projeto em mais de um município, sem rateio oficial',cegs=compartilhados[code],siga_data=meta['siga_data'],fonte_sha256=digest)
    return justificar
