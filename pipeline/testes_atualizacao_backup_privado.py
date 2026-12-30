import hashlib
import tempfile
import unittest
from pathlib import Path

from guardar_backup_privado import guardar


class R2:
    def __init__(self):
        self.objetos = {}

    def upload_file(self, caminho, bucket, chave, ExtraArgs):
        self.objetos[bucket, chave] = (Path(caminho).read_bytes(), ExtraArgs)

    def head_object(self, Bucket, Key):
        bruto, args = self.objetos[Bucket, Key]
        return {"ContentLength": len(bruto), "Metadata": args["Metadata"]}


class BackupPrivado(unittest.TestCase):
    def test_preserva_dados_apenas_no_prefixo_privado(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = Path(t)
            arquivo = raiz / "gold" / "manifesto.json"
            arquivo.parent.mkdir()
            arquivo.write_bytes(b"teste")
            s3 = R2()
            self.assertEqual(guardar(s3, "bucket", raiz, "12", "1", "atualizar", "saude"), 1)
            [(key, (bruto, args))] = s3.objetos.items()
            self.assertEqual(key, ("bucket", "backups/actions/12/1/atualizar/saude/gold/manifesto.json"))
            self.assertEqual(args["Metadata"]["sha256"], hashlib.sha256(bruto).hexdigest())
            self.assertEqual(args["CacheControl"], "private, no-store")

    def test_identificador_invalido(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                guardar(R2(), "bucket", t, "12", "1", "atualizar", "../gold")

    def test_sem_backup(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(guardar(R2(), "bucket", Path(t) / "ausente", "12", "1", "job"), 0)
