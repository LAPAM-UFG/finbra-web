"""Casos que poderiam publicar cobertura parcial, dados antigos ou perder séries."""
import io
import json
import tempfile
import types
import unittest
import zipfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from requests import Response
from requests.exceptions import ChunkedEncodingError

from automacao_saude import completos,UFS,mesclar
from automacao_derivados import perdas
from automacao_contexto import Contexto


class TestFontes(unittest.TestCase):
    def test_download_tematico_aceita_selecao_principal_atual_e_confere_os_nomes(self):
        from downloads_enxuto import KEYS, validar_selecao_principal

        colunas = [*KEYS, *(f'variavel_{i}' for i in range(300))]
        dicionario = [{'variavel': nome, 'arquivo_principal': True} for nome in colunas]
        dicionario.append({'variavel': 'so_no_arquivo_tematico', 'arquivo_principal': False})
        dicionario[1].pop('arquivo_principal')
        validar_selecao_principal(colunas, dicionario, 300)

        dicionario[0]['variavel'] = 'identificador_incorreto'
        with self.assertRaisesRegex(ValueError, 'diverge das colunas publicadas'):
            validar_selecao_principal(colunas, dicionario, 300)

    def test_mobilidade_preserva_ids_de_combustivel_depois_da_curadoria(self):
        from mobilidade import ids_combustivel, normalizar_combustivel

        publicados = [
            {'id': 'mob_cb_03', 'nome': 'Combustível: Álcool ou gasolina', 'categoria_original': 'ALCOOL/GASOLINA'},
            {'id': 'mob_cb_18', 'nome': 'Combustível: Gasolina'},
            {'id': 'mob_cb_total', 'nome': 'Veículos no cadastro de combustível'},
        ]
        rotulos = [normalizar_combustivel(x) for x in ['Álcool / Gasolina', 'GASOLINA', 'HIDROGÊNIO']]
        esperado = {'ALCOOL/GASOLINA': 'mob_cb_03', 'GASOLINA': 'mob_cb_18', 'HIDROGENIO': 'mob_cb_19'}
        self.assertEqual(ids_combustivel(rotulos, publicados), esperado)

        publicados.append({'id': 'mob_cb_20', 'nome': 'Combustível: Gasolina', 'categoria_original': 'GASOLINA'})
        with self.assertRaisesRegex(ValueError, 'Categoria de combustível ambígua'):
            ids_combustivel(rotulos, publicados)

    def test_sinesp_refaz_download_interrompido_e_grava_apenas_planilha_integra(self):
        import seguranca_fontes as fonte

        url = 'https://www.gov.br/mj/bancovde-2025.xlsx/@@download/file'
        pagina = Response()
        pagina.status_code = 200
        pagina._content = f'<a href="{url}">2025</a>'.encode()
        arquivo = io.BytesIO()
        with zipfile.ZipFile(arquivo, 'w') as planilha:
            planilha.writestr('xl/workbook.xml', '<workbook/>')
        planilha = Response()
        planilha.status_code = 200
        planilha._content = arquivo.getvalue()

        with tempfile.TemporaryDirectory() as d:
            falha = ChunkedEncodingError('leitura interrompida')
            destino = Path(d) / 'sinesp' / 'bancovde-2025.xlsx'
            destino.parent.mkdir()
            with zipfile.ZipFile(destino, 'w') as anterior:
                anterior.writestr('xl/workbook.xml', '<edicaoAnterior/>')
            with patch.object(fonte, 'sleep'), patch.object(fonte.requests, 'get', side_effect=[pagina, falha, planilha]) as get:
                fonte.adquirir(d, revalidar=True)
            edicao = json.loads((Path(d) / 'sinesp_fontes.json').read_bytes())
            registro, = edicao['arquivos']
            self.assertEqual(Path(d) / registro['arquivo'], destino)
            self.assertEqual([chamada.args[0] for chamada in get.call_args_list], [fonte.PAGINA, url, url])
            self.assertEqual(destino.read_bytes(), arquivo.getvalue())
            self.assertEqual(registro['sha256'], fonte.sha(destino))
            self.assertFalse(destino.with_suffix('.xlsx.parte').exists())

    def test_sinesp_refaz_apenas_trecho_interrompido_da_mesma_edicao(self):
        import seguranca_fontes as fonte

        class RespostaInterrompida(Response):
            @property
            def content(self):
                raise ChunkedEncodingError('leitura do trecho interrompida')

        arquivo = io.BytesIO()
        with zipfile.ZipFile(arquivo, 'w') as planilha:
            planilha.writestr('xl/workbook.xml', '<workbook/>')
        dados = arquivo.getvalue()
        tamanho = len(dados)
        meio = tamanho // 2 + 1

        def trecho(inicio, fim, tipo=Response):
            resposta = tipo()
            resposta.status_code = 206
            resposta.headers.update({'Content-Range': f'bytes {inicio}-{fim}/{tamanho}', 'ETag': '"edicao"'})
            resposta._content = dados[inicio:fim + 1]
            resposta._content_consumed = True
            return resposta

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(fonte, 'TAMANHO_TRECHO', meio),
            patch.object(fonte, 'sleep'),
            patch.object(fonte.requests, 'get', side_effect=ChunkedEncodingError('transferência inteira interrompida')) as get,
            patch.object(fonte.requests.Session, 'get', side_effect=[
                trecho(0, meio - 1),
                trecho(meio, tamanho - 1, RespostaInterrompida),
                trecho(meio, tamanho - 1),
            ]) as get_parcial,
        ):
            destino = Path(d) / 'bancovde-2025.xlsx'
            fonte.baixar_planilha('https://www.gov.br/mj/planilha.xlsx', destino)
            self.assertEqual(get.call_count, 3)
            requisicoes = [chamada.kwargs['headers'] for chamada in get_parcial.call_args_list]
            segundo = f'bytes={meio}-{tamanho - 1}'
            self.assertEqual([h['Range'] for h in requisicoes], [f'bytes=0-{meio - 1}', segundo, segundo])
            self.assertEqual([h.get('If-Range') for h in requisicoes], [None, '"edicao"', '"edicao"'])
            self.assertEqual(destino.read_bytes(), dados)
            self.assertFalse(destino.with_suffix('.xlsx.parte').exists())

    def test_sinesp_recusa_trecho_de_outra_edicao_ou_fora_da_ordem(self):
        import seguranca_fontes as fonte

        def trecho(intervalo, etag):
            resposta = Response()
            resposta.headers.update({'Content-Range': intervalo, 'ETag': etag})
            resposta._content = b'abc'
            return resposta

        casos = (
            (trecho('bytes 3-5/6', '"nova"'), 'mudou durante a transferência'),
            (trecho('bytes 0-2/6', '"edicao"'), 'fora da ordem'),
        )
        for resposta, mensagem in casos:
            with (
                self.subTest(mensagem=mensagem),
                tempfile.TemporaryDirectory() as d,
                patch.object(fonte, 'TAMANHO_TRECHO', 3),
                patch.object(fonte, 'consultar', side_effect=[
                    ChunkedEncodingError('transferência inteira interrompida'),
                    trecho('bytes 0-2/6', '"edicao"'),
                    resposta,
                ]),
            ):
                destino = Path(d) / 'bancovde-2025.xlsx'
                with self.assertRaisesRegex(ValueError, mensagem):
                    fonte.baixar_planilha('https://www.gov.br/mj/planilha.xlsx', destino)
                self.assertFalse(destino.exists())
                self.assertFalse(destino.with_suffix('.xlsx.parte').exists())

    def test_sinesp_recusa_planilha_com_crc_invalido(self):
        import seguranca_fontes as fonte

        arquivo = io.BytesIO()
        with zipfile.ZipFile(arquivo, 'w') as planilha:
            planilha.writestr('xl/workbook.xml', '<workbook/>')
        resposta = Response()
        resposta._content = arquivo.getvalue().replace(b'<workbook/>', b'<workboox/>')
        with tempfile.TemporaryDirectory() as d, patch.object(fonte, 'consultar', return_value=resposta):
            destino = Path(d) / 'bancovde-2025.xlsx'
            with self.assertRaisesRegex(ValueError, 'Planilha Sinesp inválida ou incompleta'):
                fonte.baixar_planilha('https://www.gov.br/mj/planilha.xlsx', destino)
            self.assertFalse(destino.exists())
            self.assertFalse(destino.with_suffix('.xlsx.parte').exists())

    def test_listagem_datasus_reabre_sessao_apos_timeout(self):
        import automacao_saude

        pasta = 'SIM/CID10/DORES'
        nome = pasta + '/DOGO2025.dbc'
        sessao = types.SimpleNamespace()
        with (
            patch.object(automacao_saude, 'sleep'),
            patch('saude_baixar.conectar', side_effect=[TimeoutError(), nullcontext(sessao)]) as conectar,
            patch('saude_baixar.arquivos', return_value=[(nome, 123)]) as arquivos,
        ):
            self.assertEqual(automacao_saude.listar(pasta), [dict(arquivo=nome, bytes=123)])
        self.assertEqual(conectar.call_count, 2)
        arquivos.assert_called_once_with(sessao, pasta, False)

    def test_user_agent_fns_preserva_validacao_condicional_e_hash(self):
        class Response:
            def __init__(self,status):self.status_code=status;self.headers={'Content-Length':'3','ETag':'"edicao"'}
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def raise_for_status(self):pass
            def iter_content(self,*args):yield b'abc'
        with tempfile.TemporaryDirectory()as d:
            ctx=Contexto.__new__(Contexto);ctx.fontes=Path(d)
            with patch('automacao_contexto.HTTP.get',side_effect=[Response(200),Response(304),Response(304)])as get:
                args=('https://portalfns.saude.gov.br/oficial.xlsx','fns.xlsx')
                first=ctx.obter_oficial(*args,headers={'User-Agent':'finbra-web/pesquisa'})
                self.assertEqual(first,ctx.obter_oficial(*args,headers={'User-Agent':'finbra-web/pesquisa'}))
                self.assertEqual(get.call_args.kwargs['headers'],{'Accept-Encoding':'identity','User-Agent':'finbra-web/pesquisa','If-None-Match':'"edicao"'})
                (ctx.fontes/'fns.xlsx').write_bytes(b'corrompido')
                with self.assertRaisesRegex(ValueError,'304 sem cópia íntegra'):ctx.obter_oficial(*args,headers={'User-Agent':'finbra-web/pesquisa'})

    def test_temporario_so_pode_ser_descartado_dentro_da_rotina(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);ctx=Contexto.__new__(Contexto);ctx.raiz=root/'rotina';ctx.fontes=ctx.raiz/'fontes';ctx.fontes.mkdir(parents=True)
            outside=root/'original';outside.mkdir();(outside/'dados').write_bytes(b'intacto')
            for p in [outside,ctx.raiz,ctx.fontes]:
                with self.assertRaises(ValueError):ctx.descartar_temporario(p)
            self.assertEqual((outside/'dados').read_bytes(),b'intacto')
            temp=ctx.fontes/'csv';temp.mkdir();(temp/'a.csv').write_bytes(b'temporario');ctx.descartar_temporario(temp);self.assertFalse(temp.exists())

    def test_api_siops_vazia_nao_apaga_arquivo_publicado(self):
        import siops
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);p=root/'ano=2025/uf=GO.parquet';p.parent.mkdir();pd.DataFrame(dict(valor=[1.])).to_parquet(p,index=False);before=p.read_bytes()
            with patch.object(siops,'SILVER_S',root),patch.object(siops,'UFS',['GO']),patch.object(siops,'consultar',return_value=[]):
                with self.assertRaisesRegex(ValueError,'já publicados'):siops.baixar([2025],True)
            self.assertEqual(p.read_bytes(),before)

    def test_api_siope_vazia_nao_apaga_arquivo_publicado(self):
        import siope
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);p=root/'indicadores/ano=2025/uf=GO.parquet';p.parent.mkdir(parents=True);pd.DataFrame(dict(valor=[1.])).to_parquet(p,index=False);before=p.read_bytes()
            def vazio(con,path):con.execute('CREATE TABLE r AS SELECT 1 AS valor WHERE false')
            with patch.object(siope,'SILVER_E',root),patch.object(siope,'baixar'),patch.object(siope,'ler',side_effect=vazio):
                with self.assertRaisesRegex(ValueError,'dados publicados'):siope.uma('indicadores',2025,'GO',True)
            self.assertEqual(p.read_bytes(),before)

    def test_series_mensais_nao_ocultam_lacunas_ao_virar_ano(self):
        from internet_fontes import validar_periodos
        full={202600+m for m in range(1,13)}|{202701,202702}
        validar_periodos(full)
        for month in [202612,202601,202701]:
            with self.assertRaises(ValueError):validar_periodos(full-{month})

    def test_sih_ano_novo_incompleto_fica_fora(self):
        refs=[dict(arquivo=f'SIHSUS/200801_/Dados/RD{uf}{y%100:02}{m:02}.dbc',bytes=1)for y in [2025,2026]for uf in UFS for m in range(1,13)]
        refs.remove(next(r for r in refs if r['arquivo'].endswith('RDGO2612.dbc')))
        got=completos(refs,'sih',2025,2026)
        self.assertEqual(len(got),27*12);self.assertTrue(all('25'in Path(r['arquivo']).name[4:6]for r in got))
        refs.remove(next(r for r in refs if r['arquivo'].endswith('RDGO2512.dbc')))
        with self.assertRaisesRegex(ValueError,'perdeu arquivos'):completos(refs,'sih',2025,2026)

    def test_sim_definitivo_nao_duplica_brasil_exige_fetais(self):
        refs=[dict(arquivo=f'SIM/CID10/DORES/DO{uf}2025.dbc',bytes=1)for uf in UFS]
        refs += [dict(arquivo='SIM/CID10/DORES/DOBR2025.dbc',bytes=1),dict(arquivo='SIM/PRELIM/DORES/DOGO2026.dbc',bytes=1)]
        with self.assertRaisesRegex(ValueError,'fetal'):completos(refs,'sim',2025,2026)
        refs.append(dict(arquivo='SIM/CID10/DOFET/DOFET25.dbc',bytes=1))
        got=completos(refs,'sim',2025,2026)
        self.assertEqual(len(got),28);self.assertNotIn('DOBR2025.dbc',[Path(r['arquivo']).name for r in got])

    def test_cnes_requer_tres_medidas_em_todas_ufs(self):
        refs=[dict(arquivo=f'CNES/200508_/Dados/{kind}/{kind}{uf}2512.dbc',bytes=1)for kind in ['ST','LT','PF']for uf in UFS]
        self.assertEqual(len(completos(refs,'cnes',2025,2025)),81)
        refs.pop()
        with self.assertRaises(ValueError):completos(refs,'cnes',2025,2025)

    def test_mescla_retificacao_so_do_ano_coletado(self):
        with tempfile.TemporaryDirectory()as d:
            a,b=Path(d)/'a.parquet',Path(d)/'b.parquet'
            pd.DataFrame(dict(ano=[2023,2024],municipio=[1,1],valor=[10,20])).to_parquet(a,index=False)
            pd.DataFrame(dict(ano=[2024,2025],municipio=[1,1],valor=[21,30])).to_parquet(b,index=False)
            mesclar(a,b);self.assertEqual(pd.read_parquet(a).valor.tolist(),[10,21,30])
            pd.DataFrame(dict(ano=[2025],municipio=[1])).to_parquet(b,index=False)
            with self.assertRaisesRegex(ValueError,'colunas perdidas'):mesclar(a,b)

    def test_populacao_svs_usa_uma_edicao_e_recusa_estratos_duplicados(self):
        import pyarrow as pa
        import saude

        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            fonte = raiz / 'IBGE/POPSVS'
            fonte.mkdir(parents=True)
            zip2025 = fonte / 'POPSBR25.zip'

            def gravar(*membros):
                with zipfile.ZipFile(zip2025, 'w') as arq:
                    for nome in membros:
                        arq.writestr(nome, nome)

            atual = pa.table(dict(cod_mun=['5208707', '5208707'], ano=['2025', '2025'],
                                  sexo=['1', '2'], idade=['35', '35'], pop=['12', '14']))
            gravar('POP25.dbf', 'POP25_2510.dbf')
            with patch.object(saude, 'GOLD_S', raiz), patch('saude_micro.ler_dbf', return_value=atual) as ler_dbf:
                with saude.conectar() as con:
                    saude.populacao(con, raiz)
                    self.assertEqual(con.execute('SELECT ano, populacao, pop_homens FROM populacao').fetchone(),
                                     (2025, 26, 12))
                self.assertEqual([c.args[0].name for c in ler_dbf.call_args_list], ['POP25_2510.dbf'])

            gravar('parte-a.dbf', 'parte-b.dbf')
            with patch.object(saude, 'GOLD_S', raiz), patch('saude_micro.ler_dbf', return_value=atual):
                with saude.conectar() as con, self.assertRaisesRegex(ValueError, 'Estimativa repetida'):
                    saude.populacao(con, raiz)

    def test_mescla_fetal_explica_zero_so_com_arquivo_nacional_e_municipio_identificado(self):
        from config import UF_POR_CODIGO

        municipio = 521540
        anterior = pd.DataFrame(dict(ano=[2024, 2025], municipio=[municipio, municipio], uf=[52, 52], obitos_fetais=[2, 1]))
        nacional = pd.DataFrame([
            dict(ano=2025, municipio=uf * 10000 + 1, uf=uf, obitos_fetais=10) for uf in UF_POR_CODIGO
        ])
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            antes, agregado, coleta, cadastro = (raiz / f'{nome}.parquet' for nome in ('antes', 'agregado', 'coleta', 'entes'))
            anterior.to_parquet(antes, index=False)
            casos = (
                (nacional, municipio * 10 + 7, True),
                (nacional[nacional.uf != 11], municipio * 10 + 7, False),
                (nacional, 5208707, False),
            )
            for dados, cod_ibge, esperado in casos:
                with self.subTest(ufs=dados.uf.nunique(), codigo=cod_ibge):
                    anterior.to_parquet(agregado, index=False)
                    dados.to_parquet(coleta, index=False)
                    pd.DataFrame(dict(cod_ibge=[cod_ibge], esfera=['M'])).to_parquet(cadastro, index=False)
                    mesclar(agregado, coleta, cadastro_obitos_fetais=cadastro)
                    resultado = pd.read_parquet(agregado)
                    retificado = resultado.loc[resultado.municipio.eq(municipio)].set_index('ano').obitos_fetais.to_dict()
                    if esperado:
                        self.assertEqual(retificado, {2024: 2, 2025: 0})
                        self.assertEqual(perdas(antes, agregado, ['ano', 'municipio']), 0)
                    else:
                        self.assertEqual(retificado, {2024: 2})
                        with self.assertRaisesRegex(ValueError, 'perderam valores'):
                            perdas(antes, agregado, ['ano', 'municipio'])

    def test_guarda_recusa_perda_de_celula_e_de_coluna(self):
        with tempfile.TemporaryDirectory()as d:
            a,b=Path(d)/'a.parquet',Path(d)/'b.parquet'
            before=pd.DataFrame(dict(cod_ibge=[5208905,5208707],ano=[2024,2024],valor=[10.,20.]))
            before.to_parquet(a,index=False);after=before.copy();after.loc[0,'valor']=None;after.to_parquet(b,index=False)
            with self.assertRaisesRegex(ValueError,'perderam valores'):perdas(a,b,['cod_ibge','ano'])
            audit=json.loads((Path(d)/'auditoria_perdas_b.json').read_bytes())
            self.assertEqual(audit['linhas_afetadas'],1)
            self.assertEqual(audit['linhas'][0]['chaves'],dict(cod_ibge=5208905,ano=2024))
            self.assertEqual(audit['linhas'][0]['perdas']['valor']['antes'],10.)
            self.assertIsNone(audit['linhas'][0]['perdas']['valor']['depois'])
            after=before.copy();after.loc[0,'valor']=11.;after.to_parquet(b,index=False)
            self.assertEqual(perdas(a,b,['cod_ibge','ano']),0)
            before[['cod_ibge','ano']].to_parquet(b,index=False)
            with self.assertRaisesRegex(ValueError,'Colunas'):perdas(a,b,['cod_ibge','ano'])

    def test_guarda_cadunico_reconhece_novo_mes_indisponivel_com_historico_preservado(self):
        from atualizacao_artefatos import Snapshot, sha
        from automacao_assistencia import justificar_indisponibilidade_cadunico

        coluna = 'soc_cad_ivcad_geral'
        codigo = 5208905
        condicao = 'protegido_ou_ausente'
        anterior = pd.DataFrame({
            'cod_ibge': [codigo], 'ano': [2026], coluna: [0.32], coluna + '_mes': [10],
            coluna + '_condicao': ['registrado'],
        })
        nova = anterior.assign(**{coluna: float('nan'), coluna + '_mes': 11, coluna + '_condicao': condicao})
        historico = pd.DataFrame(dict(
            nivel=['M', 'M'], cod_ibge=[codigo, codigo], indicador=['cad_ivcad_geral', 'cad_ivcad_geral'],
            competencia=[202610, 202611], valor=[0.32, float('nan')], condicao=['registrado', condicao],
        ))
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            a, b = raiz / 'antes.parquet', raiz / 'depois.parquet'
            cad = raiz / 'gold/assistencia/cadunico.parquet'
            cad.parent.mkdir(parents=True)
            anterior.to_parquet(a, index=False)
            nova.to_parquet(b, index=False)

            def validar_fonte(dados):
                dados.to_parquet(cad, index=False)
                ref = dict(caminho='gold/assistencia/cadunico.parquet', bytes=cad.stat().st_size, sha256=sha(cad))
                meta = {'fontes': {'assistencia': {'arquivos': {'cadunico': ref}}}}
                (raiz / 'gold/manifesto.json').write_text(json.dumps(meta), encoding='utf-8')
                return justificar_indisponibilidade_cadunico(raiz, Snapshot(raiz / 'snap', [raiz], copiar_cache=False))

            justificar = validar_fonte(historico)
            self.assertEqual(perdas(a, b, ['cod_ibge', 'ano'], justificar), 1)
            audit = json.loads((raiz / 'auditoria_perdas_depois.json').read_bytes())
            resultado = audit['linhas'][0]['perdas'][coluna]
            self.assertTrue(audit['ok'])
            self.assertEqual(resultado['condicao_depois'], condicao)
            self.assertEqual(resultado['justificativa']['competencia_anterior'], 202610)
            self.assertEqual(resultado['justificativa']['competencia_atual'], 202611)

            with self.assertRaisesRegex(ValueError, 'perderam valores'):
                perdas(a, b, ['cod_ibge', 'ano'], validar_fonte(historico.iloc[1:]))

            nova.assign(**{coluna + '_mes': 10}).to_parquet(b, index=False)
            with self.assertRaisesRegex(ValueError, 'perderam valores'):
                perdas(a, b, ['cod_ibge', 'ano'], validar_fonte(historico))

    def test_smp_descobre_semestre_futuro_e_refaz_csv_retificado(self):
        import internet_smp_fontes as s
        data=io.BytesIO()
        names=['Acessos_Telefonia_Movel_Total.csv','Densidade_Telefonia_Movel.csv','Acessos_Telefonia_Movel_2027_1S.csv','Acessos_Telefonia_Movel_2027_1S_Colunas.csv']
        with zipfile.ZipFile(data,'w')as z:
            for n in names:z.writestr(n,'conteudo oficial')
        class Remote(io.BytesIO):
            def __init__(self):
                super().__init__(data.getvalue());self.size=len(data.getvalue());self.etag='v2';self.modificado='agora';self.s=types.SimpleNamespace(close=lambda:None)
            def membro(self,item,dest):
                with zipfile.ZipFile(io.BytesIO(data.getvalue()))as z:dest.write_bytes(z.read(item.filename))
            def membro_longo(self,item,dest,prefixo=None):self.membro(item,dest)
        with tempfile.TemporaryDirectory()as d,patch.object(s,'ZipRemoto',Remote):
            root=Path(d);(root/'csv_smp').mkdir();target=root/'csv_smp'/names[2];target.write_text('arquivo antigo!')
            meta=s.adquirir(root);files=[r['arquivo']for r in meta['membros']]
            self.assertIn('csv_smp/'+names[2],files);self.assertNotIn('csv_smp/'+names[3],files)
            self.assertEqual(target.read_text(),'conteudo oficial')

    def test_todas_rotinas_possuem_executora_importavel(self):
        from automatizar_demais_bases import validar_executoras
        validar_executoras()

    def test_get_condicional_so_reusa_copia_com_hash_valido(self):
        class Response:
            status_code=200;headers={'Content-Length':'4','ETag':'novo'}
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def raise_for_status(self):pass
            def iter_content(self,*args):yield b'novo'
        with tempfile.TemporaryDirectory()as d:
            ctx=Contexto.__new__(Contexto);ctx.fontes=Path(d)
            path=Path(d)/'dados.csv';path.write_text('ruim')
            (Path(d)/'dados.csv.oficial.json').write_text(json.dumps(dict(url='https://example.org/dados',bytes=4,sha256='f'*64,etag='antigo')))
            with patch('automacao_contexto.HTTP.get',return_value=Response())as get:
                ref=ctx.obter_oficial('https://example.org/dados','dados.csv')
            self.assertNotIn('If-None-Match',get.call_args.kwargs['headers']);self.assertEqual(path.read_bytes(),b'novo');self.assertEqual(ref['bytes'],4)


if __name__=='__main__':unittest.main()
