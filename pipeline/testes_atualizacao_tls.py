"""Regressão da publicação: fontes não podem quebrar novas conexões HTTPS do R2."""
import subprocess
import sys
import unittest
from pathlib import Path


class Certificados(unittest.TestCase):
    def test_fontes_preservam_ssl_global_e_cliente_r2_ja_importado(self):
        code = '''
import ssl
import boto3
from botocore.httpsession import URLLib3Session
original = ssl.SSLContext
import externos
assert ssl.SSLContext is original
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.options |= ssl.OP_NO_COMPRESSION
session = URLLib3Session()
assert session._manager.connection_pool_kw['ssl_context'].verify_mode == ssl.CERT_REQUIRED
client = boto3.client('s3', endpoint_url='https://example.invalid', region_name='auto', aws_access_key_id='ficticia', aws_secret_access_key='ficticia')
client.close()
local = externos.HTTP.get_adapter('https://example.invalid').poolmanager.connection_pool_kw.get('ssl_context')
if local is not None:
    assert local.verify_mode == ssl.CERT_REQUIRED
    assert local.check_hostname
externos.HTTP.close()
'''
        result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).parent, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
