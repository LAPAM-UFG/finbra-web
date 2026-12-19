import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from zipfile import ZipFile

import vacinacao_baixar as coleta
from testes_vacinacao_revisao import criar_cache


class ImportacaoVacinacao(unittest.TestCase):
    def criar_pacote(self, pasta, *, sha_incorreto=False, extra=False):
        origem = pasta / 'origem'
        manifesto, pagina, _ = criar_cache(origem, sha_incorreto=sha_incorreto)
        manifesto['concluido_em'] = '2026-12-19T20:00:00+00:00'
        nome = pasta / 'captura-vacinacao.zip'
        with ZipFile(nome, 'w') as pacote:
            pacote.writestr('2024/manifesto.json', json.dumps(manifesto))
            pacote.write(pagina, f'2024/{pagina.name}')
            if extra:
                pacote.writestr('../externo.txt', 'arquivo fora da captura')
        return nome, pagina

    def test_importa_captura_valida_sem_mudar_as_paginas(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            destino = pasta / 'brutos/vacinacao'
            pacote, pagina = self.criar_pacote(pasta)
            coleta.importar_captura(pacote, destino, [2024])
            self.assertEqual((destino / '2024' / pagina.name).read_bytes(), pagina.read_bytes())

    def test_recusa_arquivo_desconhecido_ou_pagina_corrompida_antes_de_gravar(self):
        for opcoes in ({'extra': True}, {'sha_incorreto': True}):
            with self.subTest(opcoes=opcoes), tempfile.TemporaryDirectory() as d:
                pasta = Path(d)
                destino = pasta / 'brutos/vacinacao'
                pacote, _ = self.criar_pacote(pasta, **opcoes)
                with self.assertRaises(ValueError):
                    coleta.importar_captura(pacote, destino, [2024])
                self.assertFalse(destino.exists())

    def test_reabre_conexao_interrompida_sem_repetir_recusa_http(self):
        raiz = Path('brutos/vacinacao')
        with mock.patch.object(coleta, 'baixar_ano', side_effect=[ConnectionResetError(), {'completo': True}]) as baixar, \
                mock.patch.object(coleta.time, 'sleep'):
            self.assertEqual(coleta.coletar_ano(2024, raiz), {'completo': True})
            self.assertEqual(baixar.call_count, 2)

        recusa = HTTPError(coleta.URL_FONTE, 403, 'Forbidden', {}, None)
        with mock.patch.object(coleta, 'baixar_ano', side_effect=recusa) as baixar, self.assertRaises(HTTPError):
            coleta.coletar_ano(2024, raiz)
        baixar.assert_called_once_with(2024, raiz)
