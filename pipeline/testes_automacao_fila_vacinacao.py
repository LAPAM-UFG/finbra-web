import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from botocore.exceptions import ClientError

import fila_vacinacao as fila
from automacao_catalogo import selecionar
from vacinacao_notebook import competencia


class Bucket:
    def __init__(self):
        self.objetos = {}

    def put_object(self, *, Bucket, Key, Body, Metadata=None, **_):
        self.objetos[Key] = (Body, Metadata or {})

    def head_object(self, *, Bucket, Key):
        if Key not in self.objetos:
            raise ClientError({'Error': {'Code': '404'}}, 'HeadObject')
        bruto, meta = self.objetos[Key]
        return {'Metadata': meta, 'ContentLength': len(bruto)}

    def get_object(self, *, Bucket, Key):
        return {**self.head_object(Bucket=Bucket, Key=Key), 'Body': io.BytesIO(self.objetos[Key][0])}


class FilaVacinacao(unittest.TestCase):
    def setUp(self):
        self.bucket = Bucket()
        self.dados = b'captura oficial'
        self.digest = hashlib.sha256(self.dados).hexdigest()
        self.meta = {'ano-final': '2025', 'capturada-em': '2026-12-19T22:13:03Z', 'sha256': self.digest}
        self.bucket.put_object(Bucket='finbra', Key='gold/manifesto.json', Body=b'{"fontes":{}}')

    def test_plano_diario_respeita_calendario_e_inclui_captura_atrasada(self):
        fuso = ZoneInfo('America/Sao_Paulo')
        dia19 = datetime(2026, 12, 19, tzinfo=fuso)
        dia16 = datetime(2026, 12, 16, tzinfo=fuso)
        self.assertEqual([r.id for r in selecionar(agora=dia19, vacinacao_pendente=True)], ['saneamento', 'vacinacao'])
        self.assertEqual(selecionar(agora=dia16, vacinacao_pendente=False), [])
        self.assertEqual([r.id for r in selecionar(['vacinacao'], agora=dia16)], ['vacinacao'])
        self.assertEqual(competencia(datetime(2027, 1, 2, tzinfo=fuso)), '2026-12')
        self.assertEqual(competencia(datetime(2027, 1, 16, tzinfo=fuso)), '2027-01')

    def test_pendencia_respeita_ano_final_versao_publicada_e_recibo(self):
        self.assertFalse(fila.pendente(self.bucket, 'finbra', 2025))
        self.bucket.put_object(Bucket='finbra', Key=fila.ENTRADA, Body=self.dados, Metadata=self.meta)
        self.assertTrue(fila.pendente(self.bucket, 'finbra', 2025))
        self.assertFalse(fila.pendente(self.bucket, 'finbra', 2026))
        manifesto = {'fontes': {'vacinacao': {'capturas_por_ano': {'2025': '2026-12-19T22:13:03+00:00'}}}}
        self.bucket.put_object(Bucket='finbra', Key='gold/manifesto.json', Body=json.dumps(manifesto).encode())
        self.assertFalse(fila.pendente(self.bucket, 'finbra', 2025))
        self.bucket.put_object(Bucket='finbra', Key='gold/manifesto.json', Body=b'{"fontes":{}}')
        self.bucket.put_object(Bucket='finbra', Key=fila.RECIBO, Body=b'{}', Metadata={'sha256': self.digest})
        self.assertFalse(fila.pendente(self.bucket, 'finbra', 2025))

    def test_confirma_somente_apos_validar_e_recusa_zip_divergente(self):
        with tempfile.TemporaryDirectory() as pasta:
            pacote = Path(pasta) / 'vacinacao.zip'
            resultado = Path(pasta) / 'resultado.json'
            self.bucket.put_object(Bucket='finbra', Key=fila.ENTRADA, Body=b'divergente', Metadata=self.meta)
            with self.assertRaises(ValueError):
                fila.baixar(self.bucket, 'finbra', pacote, 2025)
            self.assertFalse(pacote.exists())
            self.bucket.put_object(Bucket='finbra', Key=fila.ENTRADA, Body=self.dados, Metadata=self.meta)
            self.assertEqual(fila.baixar(self.bucket, 'finbra', pacote, 2025), self.digest)
            resultado.write_text('{"rotinas":["vacinacao"],"ok":true,"publicado":false}', encoding='utf-8')
            with self.assertRaises(ValueError):
                fila.confirmar(self.bucket, 'finbra', pacote, resultado)
            self.assertTrue(fila.pendente(self.bucket, 'finbra', 2025))
            resultado.write_text('{"rotinas":["vacinacao"],"ok":true,"sem_mudanca":true}', encoding='utf-8')
            fila.confirmar(self.bucket, 'finbra', pacote, resultado)
            self.assertFalse(fila.pendente(self.bucket, 'finbra', 2025))
