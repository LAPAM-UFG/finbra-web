"""Protege a alternativa oficial, o fechamento anual e os valores publicados."""
import unittest
import tempfile
from pathlib import Path
import pandas as pd
from siope_gerencial import filtro,ler_csv,normalizar,conciliar,atualizar_silver

COLS=['ano','cod_ibge','uf','esfera','cod_indicador','codigo','grupo','indicador','valor']


def bases():
    old=pd.DataFrame([(2025,5208707,'GO','M',24,'1.1','Legais','MDE municipal',25.83),
                      (2025,52,'GO','E',24,'2.2','Outros','Outro indicador estadual',10.)],columns=COLS)
    entes=pd.DataFrame([(5208707,'GO','M'),(5221000,'GO','M'),(52,'GO','E'),
                        (3550308,'SP','M'),(35,'SP','E')],columns=['cod_ibge','uf','esfera'])
    return old,entes


def linha(**changes):
    return dict(codEnte=520870,numAno=2025,numPeri=6,codIndi=24,codExib='1.1',valIndi=25.83,**changes)


class SiopeGerencial(unittest.TestCase):
    def test_consulta_individual_e_ano_fechado(self):
        p=filtro(52,'M',[2025,2024],[24,67])
        self.assertIs(p['mediaAritimeticaSimples'],False)
        self.assertEqual((p['coEsferaAdm'],p['numPeri'],p['numAno']),(2,[6],[2024,2025]))
        self.assertEqual(filtro(53,'D',[2025],[24])['coEsferaAdm'],1)

    def test_csv_oficial_preserva_notacao_cientifica_zero_e_ausente(self):
        raw=b'COD_ENTE;NUM_ANO;NUM_PERI;COD_INDI;COD_EXIB;VAL_INDI\r\n52;2025;6;96;8.1;5.2835877311E9\r\n520870;2025;6;24;1.1;0\r\n522100;2025;6;24;1.1;\r\n'
        values=[r['valIndi']for r in ler_csv(raw)]
        self.assertEqual(values,[5283587731.1,0.,None])
        with self.assertRaisesRegex(ValueError,'Cabeçalho'):ler_csv(b'erro;mensagem\r\n500;indisponivel')

    def test_mesmo_id_tem_significados_distintos_por_esfera(self):
        old,entes=bases();m=normalizar([linha()],old,entes,'GO','M',[2025])
        state={**linha(),'codEnte':52,'codExib':'2.2','valIndi':11.}
        e=normalizar([state],old,entes,'GO','E',[2025])
        self.assertEqual((m.cod_ibge.iloc[0],m.indicador.iloc[0]),(5208707,'MDE municipal'))
        self.assertEqual((e.cod_ibge.iloc[0],e.indicador.iloc[0]),(52,'Outro indicador estadual'))
        with self.assertRaisesRegex(ValueError,'definição'):normalizar([{**state,'codExib':'1.1'}],old,entes,'GO','E',[2025])

    def test_recusa_agregacao_periodo_errado_duplicacao_e_valor_invalido(self):
        old,entes=bases()
        for changes in [{'codEnte':0},{'codEnte':355030},{'numPeri':1},{'numAno':2026},
                        {'codIndi':999},{'valIndi':float('nan')},{'valIndi':True}]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                normalizar([{**linha(),**changes}],old,entes,'GO','M',[2025])
        with self.assertRaisesRegex(ValueError,'duplicada'):normalizar([linha(),linha()],old,entes,'GO','M',[2025])

    def test_conciliacao_atualiza_zero_e_recusa_perda_de_valor(self):
        old,_=bases();new=old.copy();new.loc[new.esfera=='M','valor']=0.
        final,audit=conciliar(old,new,[2025])
        self.assertEqual(final.loc[final.esfera=='M','valor'].iloc[0],0.)
        self.assertEqual(audit['retificadas'],1)
        for changed in [new[new.esfera=='E'],new.assign(valor=None)]:
            with self.assertRaisesRegex(ValueError,'perde valores'):conciliar(old,changed,[2025])

    def test_mascara_explicita_da_fonte_preserva_so_a_celula_com_prova(self):
        raw=b'COD_ENTE;NUM_ANO;NUM_PERI;COD_INDI;COD_EXIB;VAL_INDI\r\n520870;2025;6;24;1.1;*********3132E9\r\n'
        row=ler_csv(raw)[0]
        self.assertIsNone(row['valIndi'])
        self.assertEqual(row['mascarado_na_fonte'],'*********3132E9')
        old,_=bases();new=old.copy();new.loc[new.esfera=='M','valor']=None
        proof=[dict(ano=2025,cod_ibge=5208707,cod_indicador=24,texto_fonte=row['mascarado_na_fonte'])]
        final,audit=conciliar(old,new,[2025],proof)
        self.assertEqual(final.loc[final.esfera=='M','valor'].iloc[0],25.83)
        self.assertEqual(len(audit['mascarados_preservados']),1)
        with self.assertRaisesRegex(ValueError,'perde valores'):conciliar(old,new.assign(valor=None),[2025],proof)
        with self.assertRaises(ValueError):ler_csv(raw.replace(b'*********3132E9',b'indisponivel'))

    def test_silver_reproduz_retificacao_e_novo_municipio(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/'uf=GO.parquet'
            pd.DataFrame([dict(ano=2025,uf='GO',TIPO='Municipal',COD_MUNI=520870,COD_INDI=24,
                               COD_EXIB='1.1',NOM_INDI='MDE municipal',COD_GRUP=1,NOM_GRUP_INDI='Legais',VAL_INDI='25,83')]).to_parquet(p,index=False)
            old,_=bases();new=old[old.esfera=='M'].copy();new.loc[:,'valor']=26.
            extra=new.copy();extra['cod_ibge']=5221000;extra['valor']=0.
            atualizar_silver(pd.concat([new,extra]),[p])
            df=pd.read_parquet(p).sort_values('COD_MUNI')
            self.assertEqual(df.COD_MUNI.to_list(),[520870,522100])
            self.assertEqual(df.VAL_INDI.to_list(),['26','0'])
            self.assertEqual(df.NOM_INDI.to_list(),['MDE municipal']*2)


if __name__=='__main__':unittest.main()
