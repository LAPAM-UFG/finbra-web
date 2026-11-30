"""Planilhas oficiais de benefícios emitidos em dezembro, inclusive o catálogo histórico."""
import re
import unicodedata
import zipfile
from xml.etree import ElementTree as ET

CATALOGO = 'https://www.gov.br/previdencia/pt-br/assuntos/previdencia-social/estatisticas-municipais-2000-a-2022'
PADRAO = 'https://www.gov.br/previdencia/pt-br/assuntos/previdencia-social/arquivos/ben_municipios_especie_{ano}.xlsx'
HISTORICO = {
    ano: 'https://www.gov.br/previdencia/pt-br/outros/imagens/2018/02/'
         f'Municipiosa_emitidosa_especiesa_{ano}a_divulgaa_o.xlsx'
    for ano in range(2013, 2017)
}
HISTORICO[2018] = 'https://www.gov.br/previdencia/pt-br/outros/imagens/2020/02/bena_municipiosa_especiea_2018.xlsx'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def url_arquivo(ano):
    return HISTORICO.get(ano, PADRAO.format(ano=ano))


def anos_a_conferir(existentes, fechado):
    """Revalida os dois últimos anos e tenta recuperar lacunas com URL publicada."""
    lacunas = {a for a in HISTORICO if a <= fechado} - set(existentes)
    return sorted(lacunas | set(range(max(2013, fechado - 1), fechado + 1)))


def _norm(texto):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', texto.lower())
                           if unicodedata.category(c) != 'Mn').split())


def _coluna(referencia):
    numero = 0
    for letra in re.match(r'[A-Z]+', referencia).group():
        numero = numero * 26 + ord(letra) - ord('A') + 1
    return numero - 1


def _linhas(z, folha, textos):
    for row in ET.fromstring(z.read(folha)).find('m:sheetData', NS).findall('m:row', NS):
        vals = []
        for cell in row.findall('m:c', NS):
            index = _coluna(cell.attrib['r'])
            vals.extend([''] * max(0, index + 1 - len(vals)))
            value = cell.find('m:v', NS)
            if cell.get('t') == 'inlineStr':
                text = ''.join(t.text or '' for t in cell.iter('{%s}t' % NS['m']))
            else:
                text = value.text if value is not None and value.text is not None else ''
                if cell.get('t') == 's' and text:
                    text = textos[int(text)]
            vals[index] = text
        yield vals


def ler_arquivo(arquivo, ano):
    """Seleciona a folha de quantidade de dezembro e valida o leiaute e os totais."""
    with zipfile.ZipFile(arquivo) as z:
        textos = []
        if 'xl/sharedStrings.xml' in z.namelist():
            textos = [''.join(t.text or '' for t in si.iter('{%s}t' % NS['m']))
                      for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si', NS)]
        candidatas = []
        for folha in z.namelist():
            if not re.fullmatch(r'xl/worksheets/sheet\d+\.xml', folha):
                continue
            rows = list(_linhas(z, folha, textos))
            cabecalho = _norm(' '.join(str(v) for row in rows[:7] for v in row))
            if 'quantidade de beneficios emitidos' not in cabecalho:
                continue
            if not re.search(r'dezembro\s+(?:de\s+)?' + str(ano) + r'\b', cabecalho):
                continue
            for col, esperado in [(3, 'aposentadorias'), (7, 'pensoes por morte'),
                                  (10, 'beneficios previdenciarios'), (11, 'assistenciais'), (12, 'total')]:
                titulo = _norm(' '.join(str(row[col]) for row in rows[:7] if len(row) > col))
                if esperado not in titulo:
                    raise ValueError(f'Leiaute INSS {ano}: coluna {col + 1} não corresponde a {esperado}')
            candidatas.append(rows)
        if len(candidatas) != 1:
            raise ValueError(f'INSS {ano}: folha de quantidade em dezembro ausente ou ambígua')
        saida = []
        seen = set()
        for vals in candidatas[0]:
            cod = next((int(vals[i]) for i in (0, 1) if len(vals) > i and re.fullmatch(r'\d{7}', vals[i] or '')), None)
            if cod is None:
                continue
            if cod in seen or len(vals) <= 12:
                raise ValueError(f'INSS {ano}: município duplicado ou linha truncada: {cod}')
            seen.add(cod)
            counts = [float(vals[i]) if vals[i] not in ('', None) else None for i in (3, 7, 10, 11, 12)]
            if any(n is not None and (n < 0 or not n.is_integer()) for n in counts):
                raise ValueError(f'INSS {ano}: quantidade inválida: {cod}')
            apos, pensoes, prev, assist, total = counts
            if prev is not None and assist is not None and total is not None and prev + assist != total:
                raise ValueError(f'INSS {ano}: total não fecha: {cod}')
            if apos is not None and pensoes is not None and prev is not None and apos + pensoes > prev:
                raise ValueError(f'INSS {ano}: componentes maiores que o total previdenciário: {cod}')
            saida.append((ano, cod, *counts))
        if not saida:
            raise ValueError(f'INSS {ano}: planilha sem municípios')
        return saida
