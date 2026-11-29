"""Retificações SIGA não autorizam outras perdas de valores publicados."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from atualizacao_artefatos import sha
from automacao_derivados import perdas
from automacao_energia import projetos_compartilhados


class TestRevisaoEnergia(unittest.TestCase):
    def preparar(self,root):
        fontes=root/'fontes';fontes.mkdir();base=root/'base';(base/'gold/energia').mkdir(parents=True)
        pd.DataFrame(dict(CodCEG=['A','B','C'],fase=['Construção não iniciada','Operação','Construção não iniciada'])).to_parquet(fontes/'siga_usinas.parquet',index=False)
        pd.DataFrame(dict(CodCEG=['A','A','B','B','C'],cod_ibge=[1,2,3,4,5],compartilhada=[True,True,True,True,False])).to_parquet(fontes/'siga_localizacoes.parquet',index=False)
        meta=dict(ok=True,ano=2026,siga_data='2026-11-28',arquivos={p.name:dict(arquivo=p.name,bytes=p.stat().st_size,sha256=sha(p))for p in fontes.glob('*.parquet')})
        path=fontes/'energia_normalizada.json';path.write_text(json.dumps(meta),encoding='utf-8')
        (base/'gold/energia/manifesto.json').write_text(json.dumps(dict(origens=dict(aneel=sha(path)))),encoding='utf-8')
        return base,fontes

    def linha(self,code=1):
        return dict(cod_ibge=code,ano=2026,ene_siga_projeto_mw=49.365,ene_siga_projeto_mw_cond=0,ene_siga_projeto_n=1,ene_gd_n=2)

    def test_aceita_so_projeto_compartilhado_da_edicao_fixada(self):
        with tempfile.TemporaryDirectory()as td:
            base,fontes=self.preparar(Path(td));justificar=projetos_compartilhados(base,fontes)
            old=self.linha();new={**old,'ene_siga_projeto_mw':None,'ene_siga_projeto_mw_cond':2}
            proof=justificar(old,new,'ene_siga_projeto_mw');self.assertEqual(proof['cegs'],['A']);self.assertEqual(proof['siga_data'],'2026-11-28')
            for update in [dict(cod_ibge=3),dict(cod_ibge=5),dict(ano=2025),dict(ene_siga_projeto_mw_cond=5),dict(ene_siga_projeto_n=2),dict(ene_siga_projeto_mw=0)]:
                self.assertIsNone(justificar(old,{**new,**update},'ene_siga_projeto_mw'),update)
            self.assertIsNone(justificar(old,{},'ene_siga_projeto_mw'))
            self.assertIsNone(justificar(old,new,'ene_gd_n'))

    def test_justificativa_e_auditoria_nao_desligam_guarda_geral(self):
        with tempfile.TemporaryDirectory()as td:
            root=Path(td);base,fontes=self.preparar(root);justificar=projetos_compartilhados(base,fontes)
            old=self.linha();new={**old,'ene_siga_projeto_mw':None,'ene_siga_projeto_mw_cond':2}
            a,b=root/'old.parquet',root/'new.parquet';pd.DataFrame([old]).to_parquet(a,index=False);pd.DataFrame([new]).to_parquet(b,index=False)
            with self.assertRaisesRegex(ValueError,'perderam'):perdas(a,b,['cod_ibge','ano'])
            self.assertEqual(perdas(a,b,['cod_ibge','ano'],justificar),1)
            report=json.loads((root/'auditoria_perdas_new.json').read_bytes());self.assertTrue(report['ok']);self.assertEqual(report['celulas_justificadas'],1)
            new['ene_gd_n']=None;pd.DataFrame([new]).to_parquet(b,index=False)
            with self.assertRaisesRegex(ValueError,'perderam'):perdas(a,b,['cod_ibge','ano'],justificar)
            report=json.loads((root/'auditoria_perdas_new.json').read_bytes());self.assertFalse(report['ok']);self.assertEqual(report['celulas_recusadas'],1)

    def test_revisa_todas_as_linhas_mesmo_com_amostra_limitada(self):
        with tempfile.TemporaryDirectory()as td:
            root=Path(td);a,b=root/'old.parquet',root/'new.parquet'
            old=pd.DataFrame(dict(cod_ibge=range(1,22),ano=2026,valor=1.));old.to_parquet(a,index=False);old.assign(valor=None).to_parquet(b,index=False)
            def justificar(before,after,col):return dict(motivo='fixture')if before['cod_ibge']<21 else None
            with self.assertRaisesRegex(ValueError,'21 linhas'):perdas(a,b,['cod_ibge','ano'],justificar)
            report=json.loads((root/'auditoria_perdas_new.json').read_bytes());self.assertEqual(report['celulas_justificadas'],20);self.assertEqual(report['celulas_recusadas'],1);self.assertTrue(report['amostra_limitada'])

    def test_recusa_fontes_alteradas_ou_de_outra_edicao(self):
        with tempfile.TemporaryDirectory()as td:
            base,fontes=self.preparar(Path(td));path=fontes/'siga_usinas.parquet';path.write_bytes(path.read_bytes()+b'alteracao')
            with self.assertRaisesRegex(ValueError,'Insumo SIGA divergente'):projetos_compartilhados(base,fontes)
        with tempfile.TemporaryDirectory()as td:
            base,fontes=self.preparar(Path(td));(base/'gold/energia/manifesto.json').write_text(json.dumps(dict(origens=dict(aneel='0'*64))),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'edição do painel'):projetos_compartilhados(base,fontes)


if __name__=='__main__':unittest.main()
