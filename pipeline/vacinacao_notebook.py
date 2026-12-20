"""Captura mensal no Windows e envio autenticado ao FINBRA."""
import argparse
import base64
import contextlib
import hashlib
import json
import os
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from vacinacao_baixar import ANOS, coletar_ano, empacotar_captura

URL = 'https://finbra-fontes.luanviniciusbernardelli.workers.dev/vacinacao/captura'
DIA = 16


def competencia(agora):
    dia = agora.date()
    if dia.day < DIA:
        dia = dia.replace(day=1) - timedelta(days=1)
    return dia.strftime('%Y-%m')


def enviar(pacote, capturada, ano):
    from vacinacao_chave_windows import assinar

    with pacote.open('rb') as arquivo:
        digest = hashlib.file_digest(arquivo, 'sha256').hexdigest()
        arquivo.seek(0)
        mensagem = f'FINBRA-VACINACAO-V1\n{ano}\n{capturada}\n{digest}'.encode('ascii')
        cabecalhos = {
            'Content-Type': 'application/zip',
            'X-Finbra-Ano-Final': str(ano),
            'X-Finbra-Capturada-Em': capturada,
            'X-Finbra-Sha256': digest,
            'X-Finbra-Assinatura': base64.b64encode(assinar(mensagem)).decode('ascii'),
        }
        with requests.put(URL, data=arquivo, headers=cabecalhos, timeout=(20, 180), allow_redirects=False) as resposta:
            if resposta.status_code not in (200, 201):
                raise RuntimeError(f'O FINBRA recusou o envio (HTTP {resposta.status_code})')
            recebido = resposta.json()
    if recebido.get('sha256') != digest:
        raise ValueError('O FINBRA não confirmou o arquivo enviado')
    return recebido


def executar(raiz, agora):
    periodo = raiz / 'coletas' / competencia(agora)
    recibo = periodo / 'enviada.json'
    if recibo.is_file():
        return 0

    ultimo = agora.year - 1
    rodada = periodo / f'ate-{ultimo}'
    rodada.mkdir(parents=True, exist_ok=True)
    log = rodada / 'captura.log'
    with log.open('a', encoding='utf-8', buffering=1) as saida, contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
        try:
            print(f'{agora.isoformat()} Coleta de vacinação para {periodo.name}', flush=True)
            brutos = rodada / 'brutos/vacinacao'
            pacote = rodada / 'captura-vacinacao.zip'
            if not pacote.exists():
                anos = list(range(ANOS[0], ultimo + 1))
                for ano in anos:
                    coletar_ano(ano, brutos)
                empacotar_captura(pacote, brutos, anos)
            manifesto = json.loads((brutos / str(ultimo) / 'manifesto.json').read_bytes())
            instante = datetime.fromisoformat(manifesto['concluido_em']).astimezone(timezone.utc)
            capturada = instante.strftime('%Y-%m-%dT%H:%M:%SZ')
            confirmado = enviar(pacote, capturada, ultimo)
            tmp = recibo.with_suffix('.json.parte')
            tmp.write_text(json.dumps(confirmado, ensure_ascii=False) + '\n', encoding='utf-8')
            tmp.replace(recibo)
            print(f'{datetime.now(timezone.utc).isoformat()} Captura recebida pelo FINBRA: {confirmado["sha256"]}', flush=True)
        except Exception:
            traceback.print_exc()
            return 1
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--chave-publica', action='store_true', help='Cria a chave local e exibe apenas a parte pública')
    opcoes = p.parse_args()
    if opcoes.chave_publica:
        from vacinacao_chave_windows import chave_publica

        print(base64.b64encode(chave_publica()).decode('ascii'))
        return 0
    raiz = Path(os.environ['LOCALAPPDATA']) / 'FINBRA/Vacinacao'
    return executar(raiz, datetime.now(ZoneInfo('America/Sao_Paulo')))


if __name__ == '__main__':
    raise SystemExit(main())
