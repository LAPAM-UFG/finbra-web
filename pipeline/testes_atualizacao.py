"""Proteções da atualização automática, com fontes e R2 simulados."""
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb
import pandas as pd
from botocore.exceptions import ClientError
from requests.exceptions import ConnectTimeout, SSLError

from atualizacao_artefatos import Snapshot, instalar_overlay,referencias
from atualizacao_fontes import anterior, clima_disponivel, gestao_disponivel
from atualizar_bases import executar, preparar_clima
from caged_atualizar import gravar_cbo
from munic import grupos_comparaveis
from comparacoes_fontes import Fontes
import gold
import publicacao_lote as pub


class R2:
    def __init__(self,objetos):self.objetos=dict(objetos);self.escritas=[];self.falhar=None;self.metadados={}
    def get_paginator(self,name):return self
    def paginate(self,Bucket,Prefix):
        yield dict(Contents=[dict(Key=k,Size=len(v),ETag=self.etag(v)) for k,v in self.objetos.items() if k.startswith(Prefix)])
    @staticmethod
    def etag(raw):return '"'+hashlib.md5(raw).hexdigest()+'"'
    def head_object(self,Bucket,Key):
        if Key not in self.objetos:raise ClientError({'Error':{'Code':'404'}},'HeadObject')
        raw=self.objetos[Key];return dict(ContentLength=len(raw),ETag=self.etag(raw),Metadata={'md5':hashlib.md5(raw).hexdigest(),**self.metadados.get(Key,{})})
    def get_object(self,Bucket,Key,**kwargs):return dict(self.head_object(Bucket,Key),Body=io.BytesIO(self.objetos[Key]))
    def put_object(self,**kw):
        key=kw['Key'];old=self.objetos.get(key)
        if kw.get('IfNoneMatch')=='*' and old is not None:raise ValueError('precondição')
        if 'IfMatch' in kw and (old is None or kw['IfMatch']!=self.etag(old)):raise ValueError('precondição')
        if key==self.falhar:raise RuntimeError('interrupção simulada')
        raw=kw['Body'].read()if hasattr(kw['Body'],'read')else kw['Body'];self.objetos[key]=raw;self.metadados[key]=kw.get('Metadata',{});self.escritas.append(key)
    def copy_object(self,Bucket,Key,CopySource,CopySourceIfMatch,Metadata,**kw):
        if self.head_object(Bucket,CopySource['Key'])['ETag']!=CopySourceIfMatch:raise ValueError('precondição')
        self.objetos[Key]=self.objetos[CopySource['Key']];self.metadados[Key]=Metadata


class Atualizacao(unittest.TestCase):
    def test_mes_clima_confirmado_nao_repete_probe_do_tiff_publicado(self):
        from requests import Response
        catalog=Response();catalog.status_code=200;catalog._content=b'{"extent":{"temporal":{"interval":[[null,"2026-10-31"]]}}}'
        with patch('atualizacao_fontes.HTTP.get',return_value=catalog) as get:
            result=clima_disponivel(202610)
            self.assertEqual(result['ate'],202610);self.assertTrue(result['sem_novo_mes']);self.assertEqual(get.call_count,1)

    def test_timeout_do_clima_preserva_a_ultima_competencia_na_atualizacao_conjunta(self):
        with tempfile.TemporaryDirectory() as pasta:
            root = Path(pasta) / 'rodada'
            base = root / 'base'
            (base / 'gold').mkdir(parents=True)
            manifesto = {'fontes': {'clima': {'ate': 202610}}, 'gerado_em': '2026-11-22T00:00:00Z'}
            (base / 'gold/manifesto.json').write_text(json.dumps(manifesto), encoding='utf-8')
            snap = Snapshot(base)
            with (patch('atualizar_bases.fixar_base', return_value=(base, snap, {})),
                  patch('atualizar_bases.baixar_gestao', return_value=[{'ano': 2025}]),
                  patch('atualizar_bases.subprocess.run'),
                  patch('atualizar_bases.clima_disponivel', side_effect=ConnectTimeout),
                  patch('atualizar_bases.derivados') as derivados,
                  patch('validar_atualizacao.gerar', return_value={}) as validar,
                  patch('builtins.print') as avisos):
                resultado = executar(root, ['gestao', 'clima'])

            candidato = root / 'candidato'
            manifesto_candidato = json.loads((candidato / 'gold/manifesto.json').read_bytes())
            self.assertEqual(manifesto_candidato['fontes']['clima'], manifesto['fontes']['clima'])
            self.assertEqual(resultado['fontes'], ['gestao'])
            self.assertEqual(resultado['fontes_adiadas']['clima'],
                             {'ate': 202610, 'adiado': True, 'motivo': 'ConnectTimeout'})
            self.assertEqual(json.loads((root / 'resultado.json').read_bytes()), resultado)
            self.assertIn('Coleta de clima adiada', avisos.call_args.args[0])
            derivados.assert_called_once()
            validar.assert_called_once()

    def test_clima_especifico_e_erros_de_integridade_ainda_falham(self):
        root = Path('rodada')
        for erro, permitir_adiamento in [(ConnectTimeout, False), (SSLError, True), (ValueError, True)]:
            with (self.subTest(erro=erro.__name__),
                  patch('atualizar_bases.clima_disponivel', side_effect=erro),
                  self.assertRaises(erro)):
                preparar_clima(root / 'base', root, 202610, permitir_adiamento=permitir_adiamento)

    def test_fonte_repetida_apos_429_sem_pular_competencia(self):
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from threading import Thread
        from atualizacao_fontes import HTTP
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                calls.append(self.path)
                self.send_response(429 if len(calls)==1 else 206)
                self.send_header('Retry-After','0');self.end_headers()
                self.wfile.write(b'aguarde' if len(calls)==1 else b'II*\x00')
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=Thread(target=lambda:server.serve_forever(poll_interval=.01),daemon=True);thread.start()
        try:
            with HTTP.get(f'http://127.0.0.1:{server.server_port}/202610.tif',timeout=5) as response:
                self.assertEqual(response.status_code,206);self.assertEqual(response.content,b'II*\x00')
            self.assertEqual(calls,['/202610.tif','/202610.tif'])
        finally:server.shutdown();thread.join();server.server_close()

    def test_renomeacao_oficial_preserva_valores_e_rejeita_novas_associacoes(self):
        import copy
        from atualizacao_derivados import reconciliar_geografia
        geo=dict(municipios=[[1,'Antigo','GO','11','10']],governos=[['E:52','Goiás','GO']],territorios={'1':dict(nome='Antigo',uf='GO',imediata='I:11',intermediaria='T:10')},ano_divisao=2017)
        changed=copy.deepcopy(geo);changed['municipios'][0][1]='Novo';changed['territorios']['1']['nome']='Novo'
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            def gravar(name,value):
                raw=json.dumps(value).encode();key='gold/'+name+'.json';path=root/key;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
                return dict(caminho=key,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
            oldref,newref=gravar('antiga',geo),gravar('nova',changed)
            original=dict(geografia=oldref,indices={'GO':dict(arquivo='valores-imutaveis')},indicadores=[dict(id='teste',periodos=[2013,2025])])
            anterior=dict(geografia=oldref,catalogos={'mantido':gravar('cat',original)})
            novo=dict(geografia=newref,catalogos={})
            class Writer:
                def objeto(self,name,value):return gravar(name,value)
            resolver=Snapshot(root)
            result=reconciliar_geografia(novo,anterior,Writer(),resolver)
            after=json.loads((root/novo['catalogos']['mantido']['caminho']).read_bytes())
            self.assertEqual(result,dict(rotulos=['1'],catalogos=['mantido']))
            self.assertEqual(after,{**original,'geografia':newref})
            for field,value in [('uf','SP'),('imediata','I:12'),('intermediaria','T:20')]:
                bad=copy.deepcopy(changed);bad['territorios']['1'][field]=value
                with self.assertRaisesRegex(ValueError,'geografia mudou'):
                    reconciliar_geografia(dict(geografia=gravar('outra',bad),catalogos={}),anterior,Writer(),resolver)
            bad=copy.deepcopy(changed);bad['municipios'].append([2,'Outro','GO','11','10'])
            with self.assertRaisesRegex(ValueError,'geografia mudou'):
                reconciliar_geografia(dict(geografia=gravar('outra',bad),catalogos={}),anterior,Writer(),resolver)

    def test_snapshot_http_confere_bytes_originais_e_recusa_mudanca_real(self):
        from requests import Response
        raw=b'{}';tag='"'+hashlib.md5(raw).hexdigest()+'"'
        def resposta(etag):
            r=Response();r.status_code=200;r._content=raw;r._content_consumed=True
            r.headers.update({'Content-Length':str(len(raw)),'ETag':etag});return r
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with patch('atualizacao_artefatos.requests.head',return_value=resposta(tag)) as head,patch('atualizacao_artefatos.requests.get',return_value=resposta(tag)) as get:
                result=Snapshot(root/'ok').obter('gold/a.json');self.assertEqual(result.read_bytes(),raw)
                self.assertEqual(head.call_args.kwargs['headers'],{'Accept-Encoding':'identity'})
                self.assertEqual(get.call_args.kwargs['headers'],{'Accept-Encoding':'identity'})
            with patch('atualizacao_artefatos.requests.head',return_value=resposta(tag)),patch('atualizacao_artefatos.requests.get',return_value=resposta('"outra-versao"')):
                with self.assertRaisesRegex(ValueError,'origem mudou'):Snapshot(root/'mudou').obter('gold/a.json')
                self.assertFalse((root/'mudou/gold/a.json').exists())

    def test_snapshot_repete_leitura_interrompida_e_conserva_verificacao_tls(self):
        from requests import Response
        from requests.exceptions import ChunkedEncodingError, SSLError

        conteudo = b'{"ok":true}'
        ref = dict(bytes=len(conteudo), sha256=hashlib.sha256(conteudo).hexdigest())
        valido = Response()
        valido.status_code = 200
        valido._content = conteudo
        valido._content_consumed = True
        interrompido = Response()
        interrompido.status_code = 200
        interrompido._content_consumed = True

        def fluxo_incompleto(_):
            yield b'primeira tentativa incompleta'
            raise ChunkedEncodingError('conexão encerrada antes do fim da resposta')

        interrompido.iter_content = fluxo_incompleto
        with tempfile.TemporaryDirectory() as pasta:
            root = Path(pasta)
            with (patch('atualizacao_artefatos.requests.get', side_effect=[
                      SSLError('UNEXPECTED_EOF_WHILE_READING'), interrompido, valido]) as get,
                  patch('atualizacao_artefatos.sleep')):
                resultado = Snapshot(root).obter('gold/a.json', ref)
            self.assertEqual(get.call_count, 3)
            self.assertEqual(resultado.read_bytes(), conteudo)
            self.assertFalse(resultado.with_suffix('.json.parte').exists())

            with patch('atualizacao_artefatos.requests.get', side_effect=SSLError('CERTIFICATE_VERIFY_FAILED')) as get:
                with self.assertRaisesRegex(SSLError, 'CERTIFICATE_VERIFY_FAILED'):
                    Snapshot(root).obter('gold/b.json', ref)
            self.assertEqual(get.call_count, 1)
            self.assertFalse((root / 'gold/b.json').exists())

    def test_comparacoes_guardam_etag_do_parquet_candidato(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'base/gold/munic/painel_respostas.parquet';p.parent.mkdir(parents=True);p.write_bytes(b'candidato')
            f=Fontes(root/'revisao',[root/'base'],overlay=root/'base');f.parquet_publicado('gold/munic/painel_respostas.parquet')
            self.assertEqual(f.refs['gold/munic/painel_respostas.parquet']['etag'],'"'+hashlib.md5(b'candidato').hexdigest()+'"')

    def test_referencia_assistencia_reutiliza_a_estimativa_ibge_da_edicao(self):
        from assistencia_referencias import carregar_populacao

        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            arquivo = raiz / 'silver/ibge_populacao.parquet'
            arquivo.parent.mkdir()
            pop = pd.DataFrame(dict(cod_ibge=[5208707, 5201108, 5208707], ano=[2026, 2026, 2022],
                                    populacao=[150, 80, 140], tabela=['6579', '6579', '4709']))
            pop.to_parquet(arquivo, index=False)
            grupos = {5208707, 5201108}
            fixada = carregar_populacao(raiz, grupos, ano_fixado=2026)
            self.assertEqual(fixada, {('5208707', 2026): 150, ('5201108', 2026): 80, ('5208707', 2022): 140})

            (raiz / 'ibge_populacao_2026.json').write_text(json.dumps([
                {}, {'D1C': '5208707', 'D3C': '2026', 'V': '155'}]), encoding='utf-8')
            self.assertEqual(carregar_populacao(raiz, grupos)['5208707', 2026], 155)
            with self.assertRaisesRegex(ValueError, 'Estimativa municipal do IBGE incompleta'):
                carregar_populacao(raiz, grupos, ano_fixado=2022)

    def test_curadoria_liga_tema_renomeado_sem_duplicar_par(self):
        rows=[dict(pesquisa='munic',ano=y,var='P',tipo='categorica',aba=aba,tema=aba,rotulo='Plano diretor')for y,aba in [(2021,'Planejamento'),(2025,'Plano Diretor')]]
        curated=[dict(id='m_plano',pesquisa='munic',fontes=[{k:r[k]for k in ['ano','var','aba','tema','rotulo']}for r in rows])]
        out=grupos_comparaveis(rows,curated);self.assertEqual(len(out),2);self.assertEqual({x['grupo']for x in out},{'curado-m_plano'})
        self.assertEqual(grupos_comparaveis(rows[:1],curated),[])
        curated[0]['fontes'][1]['tema']='Outro'
        with self.assertRaises(ValueError):grupos_comparaveis(rows,curated)

    def test_grafo_inclui_arquivo_e_indice_das_aberturas_clima_e_saude(self):
        refs=list(referencias(dict(clima=dict(arquivo='gold/clima/abertura.ndjson',bytes=4,sha256='a'*64,indice='gold/clima/indice.json',indice_bytes=2,indice_sha256='b'*64))))
        self.assertEqual([r['caminho'] for r in refs],['gold/clima/abertura.ndjson','gold/clima/indice.json'])
        self.assertEqual(list(referencias(dict(arquivo='bruto-local',bytes=1,sha256='a'*64))),[])

    def test_snapshot_multipart_confere_md5_e_nao_rebaixa_cache_valido(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'cache/gold/a.parquet';p.parent.mkdir(parents=True);p.write_bytes(b'conteudo')
            client=R2({'gold/a.parquet':b'conteudo'})
            with patch.object(client,'etag',return_value='"multipart-2"'),patch.object(client,'get_object') as get:
                snap=Snapshot(root/'base',[root/'cache']);out=snap.obter_r2(client,'b','gold/a.parquet',dict(bytes=8,etag='"multipart-2"'));self.assertEqual(out.read_bytes(),b'conteudo');get.assert_not_called()

    def test_mesmo_rotulo_nunca_mistura_pessoal_direto_e_indireto(self):
        rows=[dict(pesquisa='munic',aba='RH',tema=tema,rotulo='Total',ano=y,var=var,tipo='numerica') for tema,var in [('Direta','D'),('Indireta','I')] for y in [2024,2025]]
        result=grupos_comparaveis(rows)
        groups={x['var']:x['grupo'] for x in result}
        self.assertEqual(len(result),4);self.assertNotEqual(groups['D'],groups['I'])
        self.assertEqual(sorted(result,key=lambda x:(x['var'],x['ano'])),sorted(grupos_comparaveis(list(reversed(rows))),key=lambda x:(x['var'],x['ano'])))

    def test_janelas_atravessam_ano_sem_mes_zero(self):
        self.assertEqual(anterior(202601,3),[202511,202512,202601])
        self.assertEqual(anterior(202602,1),[202602])
        for m,n in [(202600,3),(202613,3),(202601,0)]:
            with self.assertRaises(ValueError):anterior(m,n)

    def test_snapshot_recusa_traversal_e_chave_vazia(self):
        with tempfile.TemporaryDirectory() as t:
            snap=Snapshot(Path(t)/'base')
            for key in ['', '../gold/a','gold/../../a','/gold/a','landing/a']:
                with self.assertRaises(ValueError):snap.obter(key)
            self.assertEqual(list(Path(t).iterdir()),[])

    def test_snapshot_nao_aceita_cache_corrompido(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'gold/a.json';p.parent.mkdir();p.write_bytes(b'alterado')
            with patch('atualizacao_artefatos.requests.get') as net:
                with self.assertRaises(ValueError):Snapshot(root).obter('gold/a.json',dict(bytes=8,sha256='0'*64))
                net.assert_not_called()
            self.assertEqual(p.read_bytes(),b'alterado')

    def test_snapshot_copia_sem_hardlink_e_confere_hash(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'cache/gold/a.json';p.parent.mkdir(parents=True);p.write_bytes(b'{}')
            dest=Snapshot(root/'base',[root/'cache']).obter('gold/a.json',dict(bytes=2,sha256=hashlib.sha256(b'{}').hexdigest()))
            dest.write_bytes(b'[]');self.assertEqual(p.read_bytes(),b'{}')

    def test_leitura_sem_copia_conserva_hash_e_evita_duplicar_series(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'cache/gold/a.ndjson';p.parent.mkdir(parents=True);p.write_bytes(b'{}\n')
            snap=Snapshot(root/'snapshot',[root/'cache'],copiar_cache=False)
            result=snap.obter('gold/a.ndjson',dict(bytes=3,sha256=hashlib.sha256(b'{}\n').hexdigest()))
            self.assertEqual(result,p);self.assertFalse((root/'snapshot').exists())

    def test_overlay_nao_pode_sobrescrever_origem(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'origem';root.mkdir();p=root/'sentinela';p.write_bytes(b'preservar')
            for dst in [root,root/'sub',root.parent]:
                with self.assertRaises(ValueError):instalar_overlay(root,dst)
            self.assertEqual(list(root.iterdir()),[p])

    def test_base_de_precos_nao_muda_no_fechamento_de_outro_ano(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'gold').mkdir();(root/'silver').mkdir()
            (root/'gold/manifesto.json').write_text('{"base_ipca":2025}')
            pd.DataFrame(dict(exercicio=[2025,2026],completo=[True,True],indice=[1.,1.1])).to_parquet(root/'silver/ipca.parquet')
            con=duckdb.connect()
            try:
                with patch.object(gold,'GOLD',root/'gold'),patch.object(gold,'SILVER',root/'silver'),patch.dict('os.environ',{},clear=True):
                    self.assertEqual(gold.ano_base_ipca(con),2025)
                    with patch.dict('os.environ',{'FINBRA_BASE_IPCA':'2026'}):self.assertEqual(gold.ano_base_ipca(con),2026)
                    with patch.dict('os.environ',{'FINBRA_BASE_IPCA':'2027'}):
                        with self.assertRaises(ValueError):gold.ano_base_ipca(con)
            finally:con.close()

    def test_cbo_preserva_sinais_e_exclui_salarios_ausentes(self):
        with tempfile.TemporaryDirectory() as t:
            con=duckdb.connect()
            try:
                con.execute('CREATE TABLE salario_minimo(aaaamm INTEGER,valor DOUBLE);INSERT INTO salario_minimo VALUES(202609,1000)')
                query="SELECT * FROM (VALUES(202609,52,'2512',1,2000.),(202609,52,'2512',-1,NULL),(202609,52,'2512',1,0.)) x(competencia,uf,cbo_familia,s,sal)"
                path=Path(t)/'exclusoes.parquet';gravar_cbo(con,query,202609,'EXC',path)
                row=con.execute('SELECT tipo,admissoes,desligamentos,saldo,salario_adm_soma,salario_adm_n,salario_adm_fora FROM read_parquet(?)',[str(path)]).fetchall()[0]
                self.assertEqual(row,('EXC',2,1,1,2000.,1,1))
            finally:con.close()

    def test_fonte_gestao_erro_de_servidor_nao_vira_edicao_anterior(self):
        from requests import Response,HTTPError
        response=Response();response.status_code=503
        with patch('atualizacao_fontes.HTTP.head',return_value=response):
            with self.assertRaises(HTTPError):gestao_disponivel('munic',2026)

    def test_chuva_em_erro_nao_e_tratada_como_mes_ainda_nao_publicado(self):
        from requests import Response,HTTPError
        catalog=Response();catalog.status_code=200;catalog._content=b'{"extent":{"temporal":{"interval":[[null,"2026-10-31"]]}}}'
        failed=Response();failed.status_code=503;failed._content_consumed=True
        with patch('atualizacao_fontes.HTTP.get',side_effect=[catalog,failed]):
            with self.assertRaises(HTTPError):clima_disponivel()


class Publicacao(unittest.TestCase):
    def preparar(self,root):
        old={k:b'{"edicao":1}' for k in pub.PONTEIROS}
        old['gold/manifesto.json']=b'{"edicao":1,"gerado_em":"2026-11-23T00:00:00Z"}'
        for key in pub.PONTEIROS:
            p=root/key;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'{"edicao":2}'if key!='gold/manifesto.json'else b'{"edicao":2,"gerado_em":"2026-11-24T00:00:00Z"}')
        return R2(old)

    def test_plano_rejeita_origem_concorrente_antes_de_enviar(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);client=self.preparar(root);expected=pub.inventario(client,'b');client.objetos['gold/manifesto.json']=b'outro'
            with self.assertRaisesRegex(ValueError,'origem mudou'):pub.planejar(client,'b',root,expected)
            self.assertEqual(client.escritas,[])

    def test_falha_apos_primeiro_raiox_preserva_alias_da_edicao_anterior(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);client=self.preparar(root);del client.objetos['gold/raiox/v13_manifesto.json'];client.objetos['gold/raiox/v12_manifesto.json']=b'{"edicao":0}'
            plan=pub.planejar(client,'b',root,pub.inventario(client,'b'));client.falhar='gold/manifesto.json'
            with self.assertRaises(RuntimeError):pub.ativar(client,'b',plan,root/'backup')
            self.assertEqual(client.objetos['gold/raiox/v13_manifesto.json'],client.objetos['gold/raiox/v12_manifesto.json'])
            self.assertEqual(client.objetos['gold/comparacoes/manifesto.json'],b'{"edicao":1}')

    def test_plano_recusa_substituicao_de_imutavel(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);client=self.preparar(root);p=root/'gold/objeto.json';p.write_bytes(b'{}');client.objetos['gold/objeto.json']=b'[]'
            (root/'gold/manifesto.json').write_text(json.dumps(dict(ref=dict(caminho='gold/objeto.json',bytes=2,sha256=hashlib.sha256(b'{}').hexdigest()))))
            with self.assertRaisesRegex(ValueError,'imutável'):pub.planejar(client,'b',root,pub.inventario(client,'b'))

    def test_falha_restaura_todos_os_objetos_ja_substituidos(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);client=self.preparar(root);old=dict(client.objetos);plan=pub.planejar(client,'b',root,pub.inventario(client,'b'));client.falhar='gold/downloads/manifesto.json'
            with self.assertRaises(RuntimeError):pub.ativar(client,'b',plan,root/'backup')
            self.assertEqual({k:client.objetos[k]for k in old},old)
            self.assertTrue(all(k.startswith('gold/versoes/')for k in set(client.objetos)-set(old)))
            for key in old:self.assertEqual((root/'backup'/key).read_bytes(),old[key])

    def test_stage_repetivel_e_global_ativado_por_ultimo(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);client=self.preparar(root);path=root/'silver/trabalho/caged_cbo/202609_MOV.parquet';path.parent.mkdir(parents=True);path.write_bytes(b'novo')
            client.objetos['gold/nao_alterado.parquet']=b'intacto';plan=pub.planejar(client,'b',root,pub.inventario(client,'b'))
            pub.stage(client,'b',plan);pub.stage(client,'b',plan)
            self.assertEqual(client.escritas.count('silver/trabalho/caged_cbo/202609_MOV.parquet'),1)
            result=pub.ativar(client,'b',plan,root/'backup');self.assertTrue(result['ok']);self.assertEqual(client.escritas[-1],'gold/manifesto.json');self.assertEqual(client.objetos['gold/nao_alterado.parquet'],b'intacto')

    def test_concorrencia_na_ativacao_nao_recebe_escrita(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);client=self.preparar(root);plan=pub.planejar(client,'b',root,pub.inventario(client,'b'));client.objetos['gold/manifesto.json']=b'mudou'
            with self.assertRaisesRegex(ValueError,'concorrente'):pub.ativar(client,'b',plan,root/'backup')
            self.assertEqual(client.escritas,[])


if __name__=='__main__':unittest.main()
