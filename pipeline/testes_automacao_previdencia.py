"""Leitura segura das planilhas anuais e recuperação do catálogo histórico."""
import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from previdencia_fontes import HISTORICO, anos_a_conferir, ler_arquivo, url_arquivo


def arquivo(path, ano=2018, rows=None, titulo='Quantidade de benefícios emitidos', duplicar_folha=False):
    w=Workbook();value=w.active;value.title='Valor no ano'
    value.cell(2,1,'Valor dos benefícios emitidos');value.cell(3,1,f'dezembro de {ano}')
    q=w.create_sheet('Quantidade')
    q.cell(2,1,titulo);q.cell(3,1,f'dezembro de {ano}')
    for col,text in [(4,'Total de Aposentadorias'),(8,'Pensões por morte'),
                     (11,'Total de benefícios previdenciários'),(12,'Benefícios assistenciais'),(13,'Total')]:
        q.cell(6,col,text)
    for n,row in enumerate(rows if rows is not None else [(1100015,2,1,4,1,5)],8):
        cod,apos,pensoes,prev,assist,total=row
        for col,val in [(1,cod),(4,apos),(8,pensoes),(11,prev),(12,assist),(13,total)]:
            q.cell(n,col,val)
    if duplicar_folha:w.copy_worksheet(q)
    w.save(path);w.close()


class Previdencia(unittest.TestCase):
    def test_urls_historicas_e_janela(self):
        self.assertEqual(anos_a_conferir([2017,2019,2020,2021,2022,2023,2024,2025],2025),
                         [2013,2014,2015,2016,2018,2024,2025])
        self.assertEqual(anos_a_conferir(range(2013,2026),2025),[2024,2025])
        self.assertIn('/2020/02/bena_municipiosa_especiea_2018.xlsx',url_arquivo(2018))
        self.assertEqual(set(HISTORICO),{2013,2014,2015,2016,2018})
        self.assertTrue(url_arquivo(2025).endswith('/ben_municipios_especie_2025.xlsx'))

    def test_quantidade_com_celulas_vazias_e_folha_de_valores_primeiro(self):
        with tempfile.TemporaryDirectory()as root:
            p=Path(root)/'2018.xlsx';arquivo(p)
            self.assertEqual(ler_arquivo(p,2018),[(2018,1100015,2.,1.,4.,1.,5.)])
            arquivo(p,rows=[(1100015,0,0,0,0,0),(1100023,None,1,4,1,5)])
            result=ler_arquivo(p,2018)
            self.assertEqual(result[0][2:],(0.,0.,0.,0.,0.))
            self.assertIsNone(result[1][2])

    def test_recusa_edicao_ou_universo_errado(self):
        with tempfile.TemporaryDirectory()as root:
            p=Path(root)/'2018.xlsx';arquivo(p,ano=2017)
            with self.assertRaisesRegex(ValueError,'ausente ou ambígua'):ler_arquivo(p,2018)
            arquivo(p,titulo='Valor dos benefícios emitidos')
            with self.assertRaisesRegex(ValueError,'ausente ou ambígua'):ler_arquivo(p,2018)
            arquivo(p,duplicar_folha=True)
            with self.assertRaisesRegex(ValueError,'ausente ou ambígua'):ler_arquivo(p,2018)

    def test_recusa_duplicacao_e_totais_inconsistentes(self):
        with tempfile.TemporaryDirectory()as root:
            p=Path(root)/'2018.xlsx'
            for rows in [[(1100015,2,1,4,1,5)]*2,[(1100015,2,1,4,1,9)],
                         [(1100015,5,1,4,1,5)],[(1100015,-1,1,4,1,5)]]:
                arquivo(p,rows=rows)
                with self.assertRaises(ValueError):ler_arquivo(p,2018)


if __name__=='__main__':unittest.main()
