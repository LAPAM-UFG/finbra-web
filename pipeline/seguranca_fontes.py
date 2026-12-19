"""Aquisição dos arquivos anuais oficiais Sinesp; cache e proveniência isolados."""
import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from html.parser import HTMLParser
from pathlib import Path
from time import sleep
from zipfile import BadZipFile, ZipFile
import requests

PAGINA='https://www.gov.br/mj/pt-br/assuntos/sua-seguranca/seguranca-publica/estatistica/dados-nacionais-1/base-de-dados-e-notas-metodologicas-dos-gestores-estaduais-sinesp-vde-2022-e-2023'
SIM='https://dadosabertos.saude.gov.br/dataset/sim'
TAMANHO_TRECHO = 1024 * 1024
ERROS_TRANSFERENCIA = (
    requests.exceptions.ChunkedEncodingError,
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
)


class Links(HTMLParser):
 def __init__(self):super().__init__();self.urls=[]
 def handle_starttag(self,tag,attrs):
  if tag=='a':self.urls.append(dict(attrs).get('href',''))
def sha(p):
 with Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()


def consultar(url, timeout, *, cliente=requests, headers=None):
    for tentativa in range(3):
        try:
            with cliente.get(url, timeout=timeout, headers=headers, stream=True) as resposta:
                resposta.raise_for_status()
                if headers and resposta.status_code != 206:
                    raise ValueError(f'A origem Sinesp não entregou o trecho solicitado: {url}')
                _ = resposta.content
                return resposta
        except ERROS_TRANSFERENCIA:
            if tentativa == 2:
                raise
            sleep(2 ** tentativa)


def baixar_em_trechos(url, destino):
    inicio = 0
    total = None
    validadores = None
    etag_forte = None
    with requests.Session() as sessao, destino.open('wb') as saida:
        while total is None or inicio < total:
            fim = inicio + TAMANHO_TRECHO - 1
            if total is not None:
                fim = min(fim, total - 1)
            headers = {'Range': f'bytes={inicio}-{fim}', 'Accept-Encoding': 'identity'}
            if etag_forte:
                headers['If-Range'] = etag_forte
            resposta = consultar(url, 60, cliente=sessao, headers=headers)
            intervalo = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', resposta.headers.get('Content-Range', ''))
            if intervalo is None or resposta.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError(f'A origem Sinesp retornou um intervalo inválido: {url}')
            recebido_inicio, recebido_fim, tamanho = map(int, intervalo.groups())
            edicao = (resposta.headers.get('ETag'), resposta.headers.get('Last-Modified'))
            if total is None:
                total, validadores = tamanho, edicao
                if edicao[0] and re.fullmatch(r'"[^"]*"', edicao[0]):
                    etag_forte = edicao[0]
            if tamanho != total or edicao != validadores:
                raise ValueError(f'A planilha Sinesp mudou durante a transferência: {url}')
            conteudo = resposta.content
            if (
                recebido_inicio != inicio
                or recebido_fim != min(fim, total - 1)
                or len(conteudo) != recebido_fim - recebido_inicio + 1
                or not conteudo
            ):
                raise ValueError(f'A origem Sinesp retornou um trecho incompleto ou fora da ordem: {url}')
            saida.write(conteudo)
            inicio = recebido_fim + 1


def baixar_planilha(url, destino):
    temporario = destino.with_suffix('.xlsx.parte')
    try:
        try:
            conteudo = consultar(url, timeout=180).content
        except ERROS_TRANSFERENCIA:
            print(f'Sinesp {destino.name}: retomando a coleta por trechos', flush=True)
            baixar_em_trechos(url, temporario)
        else:
            temporario.write_bytes(conteudo)

        # A origem nem sempre oferece ETag. Confira o CRC de todas as entradas
        # com o diretório central da planilha antes de gravar qualquer edição.
        try:
            with ZipFile(temporario) as planilha:
                if 'xl/workbook.xml' not in planilha.namelist() or planilha.testzip() is not None:
                    raise BadZipFile('conteúdo inválido')
        except BadZipFile as erro:
            raise ValueError(f'Planilha Sinesp inválida ou incompleta: {destino.name}') from erro
        temporario.replace(destino)
    finally:
        temporario.unlink(missing_ok=True)


def adquirir(fontes, *, revalidar=False):
 """Reconsulta os arquivos oficiais quando a rotina precisa verificar retificações."""
 root=Path(fontes).resolve();root.mkdir(parents=True,exist_ok=True)
 r=consultar(PAGINA,timeout=90);(root/'sinesp_pagina.html').write_bytes(r.content)
 links=Links();links.feed(r.text)
 urls=sorted(set(u for u in links.urls if re.search(r'/bancovde-20\d{2}\.xlsx/@@download/file$',u)))
 assert urls,'Nenhum arquivo anual na página oficial'
 def fetch(url):
  ano=int(re.search(r'bancovde-(20\d{2})',url)[1]);p=root/'sinesp'/f'bancovde-{ano}.xlsx';p.parent.mkdir(exist_ok=True)
  if revalidar or not p.exists():
   baixar_planilha(url,p)
  return dict(ano=ano,arquivo=p.relative_to(root).as_posix(),url=url,bytes=p.stat().st_size,sha256=sha(p))
 with ThreadPoolExecutor(max_workers=3)as pool:refs=list(pool.map(fetch,urls))
 out=dict(ok=True,adquirido_em=datetime.now(timezone.utc).isoformat(),pagina=PAGINA,pagina_sha256=sha(root/'sinesp_pagina.html'),arquivos=refs)
 (root/'sinesp_fontes.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(dict(ok=True,anos=[r['ano']for r in refs],bytes=sum(r['bytes']for r in refs))),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fontes',required=True);a=p.parse_args();adquirir(a.fontes)
