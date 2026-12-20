"""Recebe do R2 a captura autenticada que aguarda validação e publicação."""
import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from versoes_dados import inexistente

ENTRADA = 'pipeline/entradas/vacinacao/captura.zip'
RECIBO = 'pipeline/entradas/vacinacao/confirmada.json'
LIMITE = 48 * 1024 * 1024


def _metadados(client, bucket, chave):
    try:
        return client.head_object(Bucket=bucket, Key=chave)['Metadata']
    except Exception as erro:
        if inexistente(erro):
            return {}
        raise


def _validar(metadados):
    digest = metadados.get('sha256', '')
    if not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('A captura de vacinação não tem um SHA-256 válido')
    ano = metadados['ano-final']
    data = datetime.fromisoformat(metadados['capturada-em'])
    if data.tzinfo is None or not re.fullmatch('[0-9]{4}', ano):
        raise ValueError('Ano final ou data da captura de vacinação inválidos')
    return digest, int(ano), data


def pendente(client, bucket, ano_final):
    metadados = _metadados(client, bucket, ENTRADA)
    if not metadados:
        return False
    digest, ano, data = _validar(metadados)
    if ano != ano_final or digest == _metadados(client, bucket, RECIBO).get('sha256'):
        return False
    objeto = client.get_object(Bucket=bucket, Key='gold/manifesto.json')
    with objeto['Body'] as conteudo:
        capturas = json.loads(conteudo.read())['fontes'].get('vacinacao', {}).get('capturas_por_ano', {})
    publicada = capturas.get(str(ano))
    return publicada is None or data > datetime.fromisoformat(publicada)


def baixar(client, bucket, destino, ano_final):
    objeto = client.get_object(Bucket=bucket, Key=ENTRADA)
    with objeto['Body'] as corpo:
        digest, ano, _ = _validar(objeto['Metadata'])
        tamanho = objeto['ContentLength']
        if ano != ano_final or not 0 < tamanho <= LIMITE:
            raise ValueError('A captura da fila não cobre os anos fechados esperados ou tem tamanho inválido')
        pacote = corpo.read(tamanho + 1)
    if len(pacote) != tamanho or hashlib.sha256(pacote).hexdigest() != digest:
        raise ValueError('O ZIP da vacinação recebido do notebook está incompleto ou divergente')
    tmp = destino.with_suffix('.zip.parte')
    tmp.write_bytes(pacote)
    tmp.replace(destino)
    return digest


def confirmar(client, bucket, arquivo, resultado):
    relatorio = json.loads(resultado.read_bytes())
    if (relatorio.get('rotinas') != ['vacinacao'] or relatorio.get('ok') is not True or
            not (relatorio.get('publicado') or relatorio.get('sem_mudanca'))):
        raise ValueError('A captura só pode ser confirmada após publicação ou verificação de edição idêntica')
    with arquivo.open('rb') as conteudo:
        digest = hashlib.file_digest(conteudo, 'sha256').hexdigest()
    recibo = {'sha256': digest, 'publicado': relatorio.get('publicado', False)}
    client.put_object(Bucket=bucket, Key=RECIBO, Body=json.dumps(recibo).encode(), Metadata={'sha256': digest},
                      ContentType='application/json', CacheControl='no-store')
    return digest


def main():
    from r2 import cliente

    p = argparse.ArgumentParser(description=__doc__)
    comandos = p.add_subparsers(dest='comando', required=True)
    comandos.add_parser('pendente')
    comandos.add_parser('baixar').add_argument('arquivo', type=Path)
    recibo = comandos.add_parser('confirmar')
    recibo.add_argument('arquivo', type=Path)
    recibo.add_argument('resultado', type=Path)
    a = p.parse_args()
    client, bucket = cliente()
    ano = datetime.now(ZoneInfo('America/Sao_Paulo')).year - 1
    if a.comando == 'pendente':
        print('sim' if pendente(client, bucket, ano) else 'nao')
    elif a.comando == 'baixar':
        print('Captura recebida do notebook:', baixar(client, bucket, a.arquivo, ano))
    else:
        print('Captura concluída:', confirmar(client, bucket, a.arquivo, a.resultado))


if __name__ == '__main__':
    main()
