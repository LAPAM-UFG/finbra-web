"""Chave de assinatura P-256 do notebook, no repositório de chaves do usuário Windows."""
import ctypes as ct
import hashlib
import struct
from contextlib import contextmanager
from ctypes import wintypes as win

NOME_CHAVE = 'LAPAM.FINBRA.Vacinacao.Envio.v1'
PROVEDOR = 'Microsoft Software Key Storage Provider'
SEM_INTERFACE = 0x40
CHAVE_AUSENTE = 0x80090016
CHAVE_EXISTENTE = 0x8009000F


def _api():
    dll = ct.WinDLL('ncrypt.dll')
    handle = win.HANDLE
    p_handle, p_dword = ct.POINTER(handle), ct.POINTER(win.DWORD)
    texto, dword, buffer = win.LPCWSTR, win.DWORD, ct.c_void_p
    assinaturas = {
        'NCryptOpenStorageProvider': (p_handle, texto, dword),
        'NCryptOpenKey': (handle, p_handle, texto, dword, dword),
        'NCryptCreatePersistedKey': (handle, p_handle, texto, texto, dword, dword),
        'NCryptSetProperty': (handle, texto, buffer, dword, dword),
        'NCryptFinalizeKey': (handle, dword),
        'NCryptFreeObject': (handle,),
        'NCryptExportKey': (handle, handle, texto, buffer, buffer, dword, p_dword, dword),
        'NCryptSignHash': (handle, buffer, buffer, dword, buffer, dword, p_dword, dword),
    }
    for nome, parametros in assinaturas.items():
        funcao = getattr(dll, nome)
        funcao.argtypes = parametros
        funcao.restype = win.LONG
    return dll


def _conferir(resultado, operacao):
    if resultado:
        raise OSError(f'{operacao} da chave do Windows falhou (0x{resultado & 0xffffffff:08x})')


@contextmanager
def _chave(criar=False):
    dll = _api()
    provedor, chave = win.HANDLE(), win.HANDLE()
    _conferir(dll.NCryptOpenStorageProvider(ct.byref(provedor), PROVEDOR, 0), 'Abrir o provedor')
    try:
        resultado = dll.NCryptOpenKey(provedor, ct.byref(chave), NOME_CHAVE, 0, SEM_INTERFACE)
        if criar and resultado & 0xffffffff == CHAVE_AUSENTE:
            resultado = dll.NCryptCreatePersistedKey(provedor, ct.byref(chave), 'ECDSA_P256', NOME_CHAVE, 0, SEM_INTERFACE)
            if resultado & 0xffffffff == CHAVE_EXISTENTE:
                _conferir(dll.NCryptOpenKey(provedor, ct.byref(chave), NOME_CHAVE, 0, SEM_INTERFACE), 'Abrir')
            else:
                _conferir(resultado, 'Criar')
                exportacao = win.DWORD(0)
                _conferir(dll.NCryptSetProperty(chave, 'Export Policy', ct.byref(exportacao), ct.sizeof(exportacao), 0), 'Proteger')
                _conferir(dll.NCryptFinalizeKey(chave, SEM_INTERFACE), 'Finalizar')
        else:
            _conferir(resultado, 'Abrir')
        yield dll, chave
    finally:
        if chave:
            dll.NCryptFreeObject(chave)
        dll.NCryptFreeObject(provedor)


def chave_publica():
    with _chave(criar=True) as (dll, chave):
        blob, tamanho = ct.create_string_buffer(72), win.DWORD()
        _conferir(dll.NCryptExportKey(chave, None, 'ECCPUBLICBLOB', None, blob, len(blob), ct.byref(tamanho), SEM_INTERFACE), 'Ler a parte pública')
        # ECCPUBLICBLOB contém a identificação e o tamanho antes de X e Y.
        if tamanho.value != len(blob) or struct.unpack('<4sI', blob.raw[:8]) != (b'ECS1', 32):
            raise ValueError('A chave pública de envio não é P-256')
        return b'\x04' + blob.raw[8:]


def assinar(mensagem):
    resumo = ct.create_string_buffer(hashlib.sha256(mensagem).digest(), 32)
    with _chave() as (dll, chave):
        assinatura, tamanho = ct.create_string_buffer(64), win.DWORD()
        _conferir(dll.NCryptSignHash(chave, None, resumo, len(resumo), assinatura, len(assinatura), ct.byref(tamanho), SEM_INTERFACE), 'Assinar com')
        if tamanho.value != len(assinatura):
            raise ValueError('A assinatura de envio não é P-256')
        return assinatura.raw
